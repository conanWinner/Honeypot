"""Script library for agent B (docs/ke-hoach-agent-B.md, mục 3).

A script row is: id, title, category, script (A's sample lines), description,
parent_id, approved, conversation_id, review_note, and on Postgres a pgvector
column embedding_vec. Search mixes keyword overlap with vector similarity.
"""

from __future__ import annotations

import logging
import time

from sqlalchemy import select, text

from app.agent.textutil import tokenize
from app.models import Script

log = logging.getLogger(__name__)

_MARKER_SQL = (
    "SELECT col_description('scripts'::regclass, (SELECT attnum FROM pg_attribute "
    "WHERE attrelid = 'scripts'::regclass AND attname = 'embedding_vec'))"
)


# --- seed ------------------------------------------------------------------------


def describe(row: dict) -> str:
    parts = [(row.get("summary") or "").strip()]
    if row.get("red_flags"):
        parts.append("Dấu hiệu: " + "; ".join(row["red_flags"]) + ".")
    if row.get("advice"):
        parts.append("Nên làm: " + row["advice"].strip())
    return " ".join(p for p in parts if p)


def sample_lines(script_id: str, steps: list[dict]) -> str:
    """The demo card's lines for the 20 demo scripts; the steps' phrases for the others."""
    from app.data.demo_cards import CARDS

    for card in CARDS:
        if card.get("script_id") == script_id and card["loai"] == "cu":
            return "\n".join(card["loi_mau"])
    lines = []
    for step in steps or []:
        if step.get("actor", "scammer") != "scammer":
            continue
        phrases = [p for p in (step.get("phrases") or []) if p]
        if phrases:
            lines.append(f"({step.get('intent', '')}) " + " … ".join(phrases))
        elif step.get("intent"):
            lines.append(f"({step['intent']})")
    return "\n".join(lines)


def seed_scripts(session) -> int:
    """Insert the 48 hand-written scripts that are missing. Parents first."""
    from app.data.scripts import SCRIPTS

    have = set(session.scalars(select(Script.id)).all())
    rows = sorted((row for row in SCRIPTS if row["id"] not in have), key=lambda row: 0 if not row.get("parent_id") else 1)
    for row in rows:
        session.add(
            Script(
                id=row["id"],
                parent_id=row.get("parent_id"),
                title=row["title"],
                category=row["category"],
                script=sample_lines(row["id"], row.get("steps") or []),
                description=describe(row),
                approved=1,
                conversation_id=None,
                review_note="",
            )
        )
    session.flush()
    return len(rows)


# --- embeddings --------------------------------------------------------------------


def blob(script: Script) -> str:
    return "\n".join([script.title or "", script.description or "", script.script or ""])


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{float(value):.6f}" for value in values) + "]"


def _pg(session) -> bool:
    return session.get_bind().dialect.name == "postgresql"


def _write(session, script_id: str, vector: list[float]) -> None:
    session.execute(text("UPDATE scripts SET embedding_vec = CAST(:q AS vector) WHERE id = :id"), {"q": vector_literal(vector), "id": script_id})


def _usable(provider) -> bool:
    return provider is not None and not getattr(provider, "is_mock", True) and not getattr(provider, "embeddings_mock", True)


def embed_script(session, script_id: str, provider) -> None:
    """(Re)compute one script's vector. Postgres only; elsewhere search is keyword-only."""
    if not _usable(provider) or not _pg(session):
        return
    script = session.get(Script, script_id)
    if script is None:
        return
    try:
        vector = provider.embed([blob(script)])[0]
    except Exception as exc:
        from app.llm.gemini import note_embed_failure

        note_embed_failure(exc, "Không tạo được embedding cho kịch bản.")
        return
    session.flush()
    _write(session, script_id, vector)


def embedding_marker(session) -> str:
    return session.execute(text(_MARKER_SQL)).scalar() or "" if _pg(session) else ""


def backfill_embeddings(session, provider, force: bool = False) -> int:
    if not _usable(provider) or not _pg(session):
        return 0
    model = getattr(provider, "embed_model", "") or ""
    if force or (model and embedding_marker(session) != model):
        # Vectors from another model live in another space. Re-embed everything.
        session.execute(text("UPDATE scripts SET embedding_vec = NULL"))
    ids = [row[0] for row in session.execute(text("SELECT id FROM scripts WHERE embedding_vec IS NULL")).all()]
    done = 0
    for start in range(0, len(ids), 16):
        chunk = [session.get(Script, script_id) for script_id in ids[start : start + 16]]
        chunk = [script for script in chunk if script is not None]
        vectors = provider.embed([blob(script) for script in chunk])
        for script, vector in zip(chunk, vectors):
            _write(session, script.id, vector)
            done += 1
    if model:
        safe = model.replace("'", "")
        session.execute(text(f"COMMENT ON COLUMN scripts.embedding_vec IS '{safe}'"))
    return done


def embedded_count(session) -> int:
    if not _pg(session):
        return 0
    return int(session.execute(text("SELECT count(*) FROM scripts WHERE approved = 1 AND embedding_vec IS NOT NULL")).scalar() or 0)


# --- search ----------------------------------------------------------------------------


def keyword_score(message: str, document: str) -> float:
    msg = tokenize(message)
    doc = tokenize(document)
    if not msg or not doc:
        return 0.0
    return len(msg & doc) / len(msg)


def _vector_scores(session, provider, message: str, approved: tuple[int, ...], limit: int) -> dict[str, float] | None:
    if not _usable(provider) or not _pg(session):
        return None
    if time.monotonic() < float(getattr(provider, "embed_paused_until", 0) or 0):
        return None
    try:
        embedding = provider.embed([message])[0]
    except Exception as exc:
        from app.llm.gemini import note_embed_failure

        note_embed_failure(exc, "Không tạo được embedding cho câu tìm, tạm xếp theo từ khóa.")
        return None
    try:
        rows = session.execute(
            text(
                "SELECT id, 1 - (embedding_vec <=> CAST(:q AS vector)) AS score FROM scripts "
                "WHERE approved = ANY(:approved) AND embedding_vec IS NOT NULL "
                "ORDER BY embedding_vec <=> CAST(:q AS vector) LIMIT :k"
            ),
            {"q": vector_literal(embedding), "approved": list(approved), "k": limit},
        ).all()
    except Exception:
        log.warning("Truy vấn pgvector lỗi, dùng từ khóa.", exc_info=True)
        return None
    floor = float(getattr(provider, "embed_cos_floor", 0.0) or 0.0)
    span = float(getattr(provider, "embed_cos_span", 1.0) or 1.0)
    return {row.id: min(1.0, max(0.0, (float(row.score) - floor) / span)) for row in rows}


def search(session, message: str, provider, k: int = 3, approved: tuple[int, ...] = (1,), exclude: set[str] | None = None) -> list[dict]:
    """Nearest scripts. Each item: {script, score, vector, keyword}."""
    if not (message or "").strip():
        return []
    scripts = [s for s in session.scalars(select(Script).where(Script.approved.in_(approved))).all() if s.id not in (exclude or set())]
    if not scripts:
        return []
    vectors = _vector_scores(session, provider, message, approved, max(k * 4, 20))
    ranked = []
    for script in scripts:
        kw = keyword_score(message, blob(script))
        vec = None if vectors is None else vectors.get(script.id)
        score = kw if vec is None else 0.65 * vec + 0.35 * kw
        ranked.append({"script": script, "score": round(min(score, 0.99), 4), "vector": vec, "keyword": round(kw, 4)})
    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[:k]
