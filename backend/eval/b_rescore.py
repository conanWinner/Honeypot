"""Re-score a raw eval file with the current scoring code (no model calls).

    python -m eval.b_rescore /path/raw-....json [more.json ...]
"""

from __future__ import annotations

import json
import sys

from app.agentb.risk import level_of
from app.agentb.score import false_intel, risk_ok, secrets_report
from app.data.demo_cards import BY_ID
from eval.b_eval import aggregate


def rescore(rows: list[dict]) -> list[dict]:
    out = []
    for row in rows:
        if "error" in row:
            continue
        card = BY_ID[row["card"]]
        a_text = "\n".join(line for turn in row["turns"] for line in turn["a"])
        row["score"]["secrets"] = secrets_report(card, a_text, row["intel"])
        row["score"]["false_intel"] = false_intel(a_text, row["intel"])
        if row.get("system") == "new" and row.get("level") is not None:
            # Level from the stored labels with the current rule.
            row["level"] = level_of(set(row.get("labels") or []))
            row["score"]["risk_level"] = row["level"]
            row["score"]["risk_ok"] = risk_ok(card, row["level"])
        if row.get("quit") and ("hết lời mẫu" in row["quit"] or "model không đóng vai" in row["quit"]):
            row["quit"] = ""
        out.append(row)
    return out


def main() -> None:
    rows: list[dict] = []
    for path in sys.argv[1:]:
        rows += json.load(open(path))
    rows = rescore(rows)
    print(json.dumps(aggregate(rows), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
