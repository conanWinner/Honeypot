"""One-way migration from the pre-agent-B schema (docs/ke-hoach-agent-B.md, mục 13).

Runs inside init_database and is idempotent. Back up first: the old tables and
columns are dropped. The backup taken on 01/12/2026 lives outside the repo.
"""

from __future__ import annotations

import json
import logging

from sqlalchemy import inspect, text

log = logging.getLogger(__name__)

OLD_SCRIPT_COLUMNS = [
    "channel", "brand", "summary", "steps", "hooks", "red_flags", "advice", "indicators", "sources",
    "first_seen", "last_seen", "occurrence_count", "embedding", "status", "novelty_note", "relation", "merge_target",
]
OLD_TABLES = ["turn_logs", "training_messages", "training_sessions", "messages", "conversations", "personas"]


def _json(value):
    if value is None:
        return None
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


def migrate(engine) -> list[str]:
    from app.agentb.library import describe, sample_lines

    done: list[str] = []
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "scripts" in tables:
        columns = {c["name"] for c in inspector.get_columns("scripts")}
        if "summary" in columns:
            with engine.begin() as conn:
                rows = conn.execute(text("SELECT id, summary, red_flags, advice, steps, status, script, description FROM scripts")).mappings().all()
                for row in rows:
                    description = row["description"] or describe({"summary": row["summary"], "red_flags": _json(row["red_flags"]) or [], "advice": row["advice"]})
                    script = row["script"] or sample_lines(row["id"], _json(row["steps"]) or [])
                    approved = {"published": 1, "pending": 0, "rejected": -1}.get(row["status"] or "published", 1)
                    conn.execute(
                        text("UPDATE scripts SET description = :d, script = :s, approved = :a WHERE id = :id"),
                        {"d": description, "s": script, "a": approved, "id": row["id"]},
                    )
            done.append(f"điền script/description cho {len(rows)} kịch bản")
            if "embedding_vec" in columns:
                # Old vectors were built from the old columns; the backfill re-embeds from the new ones.
                with engine.begin() as conn:
                    conn.execute(text("UPDATE scripts SET embedding_vec = NULL"))
                done.append("xóa vector cũ để gắn lại")
        for column in OLD_SCRIPT_COLUMNS:
            if column in columns:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE scripts DROP COLUMN {column}"))
                done.append(f"bỏ cột scripts.{column}")
    for table in ("telegram_inboxes", "telegram_business_chats"):
        if table in tables and "conversation_id" in {c["name"] for c in inspector.get_columns(table)}:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} DROP COLUMN conversation_id"))
            done.append(f"bỏ cột {table}.conversation_id")
    if "telegram_inboxes" in tables:
        have = {c["name"] for c in inspector.get_columns("telegram_inboxes")}
        for column in ("owner_profile", "owner_setup"):
            if column not in have:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE telegram_inboxes ADD COLUMN {column} JSON"))
                done.append(f"thêm cột telegram_inboxes.{column}")
    cascade = " CASCADE" if engine.dialect.name == "postgresql" else ""
    for table in OLD_TABLES:
        if table in tables:
            with engine.begin() as conn:
                conn.execute(text(f"DROP TABLE IF EXISTS {table}{cascade}"))
            done.append(f"bỏ bảng {table}")
    if done:
        log.info("Đã chuyển database sang cấu trúc agent B: %s", "; ".join(done))
    return done
