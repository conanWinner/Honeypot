"""Retrieve library scripts with embeddings when they exist, and keywords always.

pgvector runs the nearest-neighbour query on Postgres. SQLite tests use the
same blend in Python so the ranking rules stay one piece of code.
"""

import logging
import re
import time

from sqlalchemy import select, text

from app.agent.textutil import contains_phrase, cosine, fold, tokenize
from app.models import Script

log = logging.getLogger("gianan.match")


def script_blob(script: Script) -> str:
    parts = [script.title or "", script.summary or "", script.brand or "", script.category or "", getattr(script, "description", "") or "", getattr(script, "script", "") or ""]
    parts.extend(script.hooks or [])
    parts.extend(script.red_flags or [])
    for step in script.steps or []:
        parts.append(step.get("intent") or "")
        parts.extend(step.get("phrases") or [])
    return "\n".join(parts)


_REASON_GROUPS = (
    ("hoc phi", ("hoc phi", "tien hoc", "nop hoc", "hoc phi ky")),
    ("coc nha", ("phong tro", "giu phong", "tien coc", "tien nha", "dat coc", "thu coc")),
    ("giam dinh", ("tai khoan giam dinh", "giam dinh")),
    ("phi ship", ("phi ship", "phi phat sinh", "shipper")),
    ("trung thuong", ("trung thuong", "trung giai")),
    ("tai nan", ("tai nan", "vien phi", "phau thuat", "benh vien", "tien vien")),
    ("vneid web", ("dinh danh muc 2", "nhap so can cuoc", "form tren web", "khong cai app")),
)


def ioc_overlap_boost(message: str, script) -> float:
    """Small boost when the query and a script share a distinctive indicator, not a script id."""
    from app.agent.casefile import harvest_indicators

    found = harvest_indicators(message or "")
    blob = fold(
        f"{getattr(script, 'title', '')} {getattr(script, 'summary', '')} "
        f"{' '.join(getattr(script, 'hooks', None) or [])} "
        + " ".join(str(value) for values in (getattr(script, "indicators", None) or {}).values() for value in (values or []))
    )
    compact = re.sub(r"[^a-z0-9]", "", blob)
    brand_tokens = [
        part
        for part in re.split(r"[^a-z0-9]+", fold(f"{getattr(script, 'brand', '')} {getattr(script, 'title', '')}"))
        if len(part) >= 4
    ]
    boost = 0.0
    seen: set[str] = set()
    for raw in list(found.get("urls") or []) + list(found.get("lookalikes") or []) + list(found.get("apk") or []):
        host = fold(str(raw)).split("—")[0].split("/")[0]
        compact_host = re.sub(r"[^a-z0-9]", "", host)
        for part in re.split(r"[^a-z0-9]+", host):
            if len(part) < 6 or part in seen or part in {"https", "http", "www"}:
                continue
            seen.add(part)
            if part in compact:
                boost += 0.22
        for token in brand_tokens:
            if token in seen or token not in compact_host:
                continue
            seen.add(token)
            boost += 0.22
    return min(boost, 0.35)


def reason_delta(message: str, script) -> float:
    """Claimed entity and payment reason outweigh a generic overlap on 'chuyển khoản'."""
    msg = fold(message)
    identity = fold(f"{getattr(script, 'title', '')} {getattr(script, 'brand', '')} {getattr(script, 'summary', '')} {' '.join(getattr(script, 'hooks', None) or [])}")
    msg_groups = [name for name, phrases in _REASON_GROUPS if any(phrase in msg for phrase in phrases)]
    if not msg_groups:
        return 0.0
    id_groups = [name for name, phrases in _REASON_GROUPS if any(phrase in identity for phrase in phrases)]
    if any(name in id_groups for name in msg_groups):
        return 0.34
    if id_groups:
        return -0.28
    return 0.0


def keyword_score(message: str, document: str) -> float:
    msg = tokenize(message)
    doc = tokenize(document)
    if not msg or not doc:
        return 0.0
    return len(msg & doc) / len(msg)


def best_step(message: str, steps: list[dict]) -> tuple[int, float]:
    msg_tokens = tokenize(message)
    folded_msg = fold(message or "")
    best_i, best_s = 0, 0.0
    for index, step in enumerate(steps or []):
        if step.get("actor") != "scammer":
            continue
        blob = (step.get("intent") or "") + " " + " ".join(step.get("phrases") or [])
        step_tokens = tokenize(blob)
        score = 0.0
        if msg_tokens and step_tokens:
            score = len(msg_tokens & step_tokens) / len(msg_tokens)
        for phrase in step.get("phrases") or []:
            words = [word for word in tokenize(phrase) if len(word) > 3]
            if words and sum(word in msg_tokens for word in words) / len(words) >= 0.55:
                score += 0.35
            folded_phrase = fold(phrase)
            if len(folded_phrase) > 12 and folded_phrase in folded_msg:
                score += 0.25
        if score > best_s:
            best_i, best_s = index, min(score, 1.0)
    return best_i, best_s


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{float(value):.6f}" for value in values) + "]"


def _pg_scores(session, embedding: list[float], limit: int) -> dict[str, float]:
    rows = session.execute(
        text(
            """
            SELECT id, 1 - (embedding_vec <=> CAST(:q AS vector)) AS score
            FROM scripts
            WHERE status = 'published' AND embedding_vec IS NOT NULL
            ORDER BY embedding_vec <=> CAST(:q AS vector)
            LIMIT :k
            """
        ),
        {"q": vector_literal(embedding), "k": limit},
    ).all()
    return {row.id: max(0.0, float(row.score)) for row in rows}


def _stick(ranked: list[dict], prefer_ids: set[str]) -> list[dict]:
    """Stay with the script already in play unless another one is clearly better."""
    if not prefer_ids:
        return ranked

    def preferred(item: dict) -> bool:
        script = item["script"]
        return script.id in prefer_ids or (script.parent_id or "") in prefer_ids

    chosen = [item for item in ranked if preferred(item)]
    if not chosen:
        return ranked
    chosen.sort(key=lambda item: item["score"], reverse=True)
    best_other = max((item["score"] for item in ranked if not preferred(item)), default=0.0)
    if best_other > chosen[0]["score"] + 0.22:
        return ranked
    rest = [item for item in ranked if item["script"].id != chosen[0]["script"].id]
    return [chosen[0], *rest]


def search_scripts(session, message: str, provider, k: int = 6, status: str = "published", prefer_ids: set[str] | None = None) -> list[dict]:
    scripts = list(session.scalars(select(Script).where(Script.status == status)).all())
    if not scripts or not (message or "").strip():
        return []
    embedding = None
    vector_scores: dict[str, float] | None = None
    if provider and not provider.is_mock and time.monotonic() < float(getattr(provider, "embed_paused_until", 0) or 0):
        embedding = None
    elif provider and not provider.is_mock:
        try:
            embedding = provider.embed([message])[0]
        except Exception as exc:
            from app.llm.gemini import note_embed_failure

            note_embed_failure(exc, "Không tạo được embedding cho lượt này, tạm xếp theo từ khóa.")
            embedding = None
    if embedding is not None:
        found: dict[str, float] = {}
        bind = session.get_bind()
        if bind.dialect.name == "postgresql":
            try:
                found = _pg_scores(session, embedding, max(k * 4, 20))
            except Exception:
                log.warning("Truy vấn pgvector lỗi, dùng cosine trong Python.", exc_info=True)
                found = {}
        if not found:
            for script in scripts:
                if script.embedding:
                    found[script.id] = max(0.0, cosine(embedding, script.embedding))
        # An empty map is not a vector result. Treating it as zeros halves every keyword score.
        if found:
            floor = float(getattr(provider, "embed_cos_floor", 0.0) or 0.0)
            span = float(getattr(provider, "embed_cos_span", 1.0) or 1.0)
            vector_scores = {key: min(1.0, max(0.0, (value - floor) / span)) for key, value in found.items()}
    ranked = []
    folded_message = fold(message)
    for script in scripts:
        kw = keyword_score(message, script_blob(script))
        step_index, step_score = best_step(message, script.steps or [])
        brand_boost = 0.08 if script.brand and fold(script.brand) in folded_message else 0.0
        # Missing embedding stays None so that script keeps its keyword score.
        vec = None if vector_scores is None else vector_scores.get(script.id)
        if vec is None:
            score = 0.62 * kw + 0.38 * step_score + brand_boost
        else:
            score = 0.48 * vec + 0.30 * kw + 0.22 * step_score + brand_boost
        score += reason_delta(message, script)
        score += ioc_overlap_boost(message, script)
        ranked.append(
            {
                "script": script,
                "score": round(min(score, 0.97), 4),
                "step_index": step_index,
                "step_score": round(step_score, 4),
                "vector": None if vec is None else round(vec, 4),
            }
        )
    ranked.sort(key=lambda item: item["score"], reverse=True)
    return _stick(ranked, prefer_ids or set())[:k]


def branch_hint(message: str, persona, ranked: list[dict], scripts: list[Script]) -> dict:
    empty = {"detected": False, "kind": "none", "hook": "", "description": "", "variant_script_id": ""}
    if not ranked:
        return empty
    by_id = {script.id: script for script in scripts}
    top = ranked[0]["script"]
    root_id = top.parent_id or top.id
    family_ids = {root_id, top.id}
    for script in scripts:
        if script.parent_id == root_id or script.id == root_id:
            family_ids.add(script.id)
    hits = []
    for token in persona.hook_tokens or []:
        if contains_phrase(message, token):
            hits.append(token)
    if not hits:
        return empty
    hook = hits[0]

    def carries(script: Script, token: str) -> bool:
        return contains_phrase(script_blob(script), token)

    carriers = [by_id[sid] for sid in family_ids if sid in by_id and carries(by_id[sid], hook)]
    variant = next((script for script in carriers if script.parent_id), None)
    if variant is not None:
        return {
            "detected": True,
            "kind": "known_variant",
            "hook": hook,
            "description": f"Khớp nhánh đã có trong thư viện: {variant.title}",
            "variant_script_id": variant.id,
        }
    if carriers:
        return empty
    return {
        "detected": True,
        "kind": "new",
        "hook": hook,
        "description": f"Đối phương khai thác hoàn cảnh riêng («{hook}») chưa có trong kịch bản đang khớp.",
        "variant_script_id": "",
    }


def settle_new_branch(kind: str, hook: str, detected: bool, description: str, message: str, scripts: list, root_id: str) -> dict | None:
    """A new-branch flag has to miss the matched root and every variant of that root."""
    if kind != "new":
        return None
    family = [script for script in scripts if script.id == root_id or (script.parent_id or "") == root_id]
    if not family:
        return None
    # Match the claimed hook, not the whole turn. A long turn always shares "chuyển" with the root.
    needle = (hook or "").strip() or (message or "").strip()
    carriers = [script for script in family if _family_covers(script, needle)]
    if not carriers:
        return None
    root = next((script for script in carriers if script.id == root_id), None)
    if root is not None:
        return {"detected": False, "kind": "none", "hook": "", "description": "", "variant_script_id": ""}
    child = next((script for script in carriers if script.parent_id), None)
    if child is not None:
        return {
            "detected": True,
            "kind": "known_variant",
            "hook": hook or needle[:80],
            "description": description or f"Khớp nhánh đã có trong thư viện: {child.title}",
            "variant_script_id": child.id,
        }
    return {"detected": False, "kind": "none", "hook": "", "description": "", "variant_script_id": ""}


def _family_covers(script, text: str) -> bool:
    if not (text or "").strip():
        return False
    blob = script_blob(script)
    if contains_phrase(blob, text):
        return True
    msg = tokenize(text)
    doc = tokenize(blob)
    if len(msg) >= 2 and len(msg & doc) / len(msg) >= 0.55:
        return True
    folded_msg = fold(text)
    for phrase in (script.hooks or []) + [script.title or "", script.summary or ""]:
        folded_phrase = fold(phrase)
        if len(folded_phrase) >= 8 and folded_phrase in folded_msg:
            return True
    for step in script.steps or []:
        for phrase in step.get("phrases") or []:
            folded_phrase = fold(phrase)
            if len(folded_phrase) >= 10 and (folded_phrase in folded_msg or folded_msg in folded_phrase):
                return True
            words = [word for word in tokenize(phrase) if len(word) > 3]
            if words and sum(word in msg for word in words) / len(words) >= 0.6:
                return True
    return False


# Thresholds for telling a new scam from a known one. Tuned on the mock (keyword)
# path against the 48 seed scripts; re-measure once real embeddings are on.
# A turn below MATCH_SIGNAL_SCORE carries no signal (filler such as "còn đó không").
# A family is established by one turn at MATCH_STRONG_SCORE or two at the signal score.
MATCH_SIGNAL_SCORE = 0.55
MATCH_STRONG_SCORE = 0.75
# Measured with real embeddings (text-embedding-3-small) on the eval set: known
# scams score 0.92-0.97 on the whole transcript, new ones 0.62-0.69. On the
# keyword-only path known scams score 0.86 and up. 0.80 sits between both.
EXTRACT_STRONG_SCORE = 0.80
EXTRACT_MIN_CONSISTENCY = 0.5


def family_of(script) -> str:
    if script is None:
        return ""
    return script.parent_id or script.id


def raw_best(ranked: list[dict]) -> dict:
    """The highest-scoring hit, ignoring the reorder that keeps the current script on top."""
    if not ranked:
        return {"family": "", "script_id": "", "score": 0.0}
    best = max(ranked, key=lambda item: item["score"])
    return {"family": family_of(best["script"]), "script_id": best["script"].id, "score": float(best["score"])}


def _signal(log: list[dict]) -> list[dict]:
    return [item for item in log or [] if item.get("family") and float(item.get("score") or 0) >= MATCH_SIGNAL_SCORE]


def consistency(log: list[dict], family: str) -> float:
    """Share of the turns that carried a signal which pointed at this family."""
    signal = _signal(log)
    if not signal or not family:
        return 0.0
    return sum(1 for item in signal if item.get("family") == family) / len(signal)


def match_strength(log: list[dict]) -> dict:
    """Is the conversation so far clearly one library family?

    A known scam has at least one turn that matches a family strongly, or keeps
    returning to it. A new scam drifts: each line brushes a different script
    that shares a few words with it, and none of them gets established.
    """
    support: dict[str, list[float]] = {}
    for item in _signal(log):
        support.setdefault(item["family"], []).append(float(item["score"]))
    established = {
        family: scores
        for family, scores in support.items()
        if max(scores) >= MATCH_STRONG_SCORE or len(scores) >= 2
    }
    if not established:
        best = max((float(item.get("score") or 0) for item in log or []), default=0.0)
        return {"weak": True, "family": "", "score": round(best, 3), "consistency": 0.0}
    family = max(established, key=lambda key: (len(established[key]), max(established[key])))
    return {
        "weak": False,
        "family": family,
        "score": round(max(established[family]), 3),
        "consistency": round(consistency(log, family), 3),
    }


def classify_transcript(session, scammer_messages: list[str], log: list[dict], provider) -> dict:
    """Match the whole scammer side once, then check that the turns agreed on it."""
    text = " ".join(message for message in scammer_messages if message)
    ranked = search_scripts(session, text, provider, k=3)
    if not ranked:
        return {"strong": False, "family": "", "script_id": "", "score": 0.0, "consistency": 0.0, "title": ""}
    best = ranked[0]
    family = family_of(best["script"])
    share = consistency(log, family) if _signal(log) else 0.0
    score = float(best["score"])
    strong = score >= EXTRACT_STRONG_SCORE and share >= EXTRACT_MIN_CONSISTENCY
    return {
        "strong": strong,
        "family": family,
        "script_id": best["script"].id,
        "title": best["script"].title,
        "score": round(score, 3),
        "consistency": round(share, 3),
    }


def candidate_payload(ranked: list[dict]) -> list[dict]:
    payload = []
    for item in ranked:
        script = item["script"]
        steps = []
        for index, step in enumerate(script.steps or []):
            phrases = step.get("phrases") or []
            steps.append(
                {
                    "index": index,
                    "actor": step.get("actor"),
                    "intent": step.get("intent"),
                    "phrase": phrases[0] if phrases else "",
                }
            )
        payload.append(
            {
                "script_id": script.id,
                "title": script.title,
                "category": script.category,
                "brand": script.brand,
                "parent_id": script.parent_id or "",
                "retrieval_score": item["score"],
                "heuristic_step_index": item["step_index"],
                "heuristic_step_score": item["step_score"],
                "hooks": script.hooks or [],
                "steps": steps,
            }
        )
    return payload
