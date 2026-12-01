"""Library fields for agent B: `script` (A's sample lines) and `description` (mục 3).

The 48 hand-written scripts store their content in the old structured columns.
This fills the two new columns from them: the 20 demo scripts use the demo
card's sample lines verbatim, the others use the phrases of each step.
"""

from __future__ import annotations

from sqlalchemy import select

from app.models import Script


def describe_old(row: Script) -> str:
    """description from summary, red flags and advice."""
    parts = [(row.summary or "").strip()]
    if row.red_flags:
        parts.append("Dấu hiệu: " + "; ".join(row.red_flags) + ".")
    if row.advice:
        parts.append("Nên làm: " + row.advice.strip())
    return " ".join(p for p in parts if p)


def sample_lines(script_id: str, steps: list[dict]) -> str:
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


def fill_new_columns(session) -> int:
    """Fill script/description where empty. Idempotent."""
    changed = 0
    for row in session.scalars(select(Script)).all():
        if not (row.description or "").strip():
            row.description = describe_old(row)
            changed += 1
        if not (row.script or "").strip() and row.conversation_id is None:
            row.script = sample_lines(row.id, row.steps or [])
            changed += 1
        if row.status == "published" and row.approved != 1:
            row.approved = 1
        elif row.status == "pending" and row.approved != 0:
            row.approved = 0
        elif row.status == "rejected" and row.approved != -1:
            row.approved = -1
    return changed
