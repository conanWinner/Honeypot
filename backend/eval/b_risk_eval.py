"""Risk level on single public messages (docs/ke-hoach-agent-B.md, mục 7, Kiểm chứng).

    python -m eval.b_risk_eval --path ../.cache/imports/hf/full_dataset.csv --per-label 60 --parallel 6

For each sampled message: a fresh chat, the message as A's first turn, one B draft
(nothing sent), and the risk level B's labels produce. Reports, per raw label,
the share at level >= 2 and >= 1. Uses EVAL_DATABASE_URL like eval.b_eval.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", default="../.cache/imports/hf/full_dataset.csv")
    parser.add_argument("--per-label", type=int, default=60)
    parser.add_argument("--parallel", type=int, default=6)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", default=os.environ.get("EVAL_OUT") or str(Path(tempfile.gettempdir()) / "b-eval"))
    args = parser.parse_args()
    url = os.environ.get("EVAL_DATABASE_URL") or f"sqlite+pysqlite:///{tempfile.mkstemp(suffix='.sqlite')[1]}"
    os.environ["DATABASE_URL"] = url
    os.environ["ADMIN_TOKEN"] = ""
    os.environ["RATE_LIMIT_ENABLED"] = "false"
    from app.config import get_settings

    get_settings.cache_clear()
    from fastapi.testclient import TestClient

    from app.agentb.chats import create_chat, receive
    from app.agentb.turn import draft_turn, finish_analysis
    from app.main import create_app
    from scripts.import_public_datasets import parse_huggingface_csv

    rows = parse_huggingface_csv(Path(args.path))
    rng = random.Random(args.seed)
    sample = []
    for label in sorted({row["label"] for row in rows}):
        group = [row for row in rows if row["label"] == label]
        sample += rng.sample(group, min(args.per_label, len(group)))
    app = create_app()
    results: list[dict] = []
    lock = threading.Lock()
    with TestClient(app):
        provider, settings, factory = app.state.provider, app.state.settings, app.state.Session
        print(f"provider={provider.name} mock={provider.is_mock} n={len(sample)}", flush=True)

        def run(row):
            started = time.perf_counter()
            with factory() as session:
                chat = create_chat(session, provider, data_use="private")
                receive(session, chat, row["text"])
                session.commit()
                try:
                    draft = draft_turn(session, chat, provider, settings)
                    if draft:
                        finish_analysis(draft, 1, 60)
                except Exception as exc:
                    return {"label": row["label"], "error": repr(exc)}
                session.rollback()
            item = {
                "label": row["label"], "text": row["text"][:300], "level": draft.level if draft else None,
                "labels": [x["nhan"] for x in (draft.labels if draft else [])], "reply": draft.parts if draft else [],
                "fallback": draft.fallback if draft else None, "seconds": round(time.perf_counter() - started, 1),
            }
            with lock:
                results.append(item)
            return item

        with ThreadPoolExecutor(max_workers=args.parallel) as pool:
            list(pool.map(run, sample))
    summary = {}
    for label in sorted({r["label"] for r in results}):
        group = [r for r in results if r["label"] == label and r.get("level") is not None]
        if not group:
            continue
        summary[label] = {
            "n": len(group),
            "muc_tu_2": round(sum(1 for r in group if r["level"] >= 2) / len(group), 3),
            "muc_tu_1": round(sum(1 for r in group if r["level"] >= 1) / len(group), 3),
            "muc_trung_binh": round(statistics.mean(r["level"] for r in group), 2),
            "loi": sum(1 for r in results if r["label"] == label and "error" in r),
        }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (out / f"risk-raw-{stamp}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    (out / f"risk-summary-{stamp}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"raw: {out / f'risk-raw-{stamp}.json'}")


if __name__ == "__main__":
    main()
