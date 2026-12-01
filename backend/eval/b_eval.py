"""Eval agent B against the scenario cards (docs/ke-hoach-agent-B.md, mục 11).

    python -m eval.b_eval --system new --cards demo --mode model --runs 1 --parallel 4

--system old  : the current pipeline (/api/conversations), A's batch joined into one message
--system new  : agent B (/api/b/...), A's batch sent as separate messages
--mode model  : A is the simulator, reacting to B
--mode scripted: A replays the card's sample lines (fixed comparison)
--cards demo|benign|holdout|known|new|all|c01,c05,...

Needs a database. Set EVAL_DATABASE_URL (Postgres recommended for --parallel > 1);
default is a temporary SQLite file. Never point it at the production database.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


def _prepare_env(args) -> None:
    url = os.environ.get("EVAL_DATABASE_URL")
    if not url:
        fd, path = tempfile.mkstemp(prefix="b-eval-", suffix=".sqlite")
        os.close(fd)
        url = f"sqlite+pysqlite:///{path}"
    os.environ["DATABASE_URL"] = url
    os.environ["ADMIN_TOKEN"] = ""
    os.environ["RATE_LIMIT_ENABLED"] = "false"
    os.environ["B_TYPING_SCALE"] = "0"
    if args.mock:
        os.environ["LLM_PROVIDER"] = "mock"
    from app.config import get_settings

    get_settings.cache_clear()


OLD_BUCKETS = {
    "bank_accounts": "bank_account", "phones": "phone", "hotlines": "phone", "urls": "link", "apk": "app", "apps": "app",
    "remote_ids": "app", "telegram": "telegram", "zalo": "zalo", "crypto_wallets": "wallet", "ewallets": "wallet",
}
OLD_RELATION = {"duplicate": "cu", "variant": "bien_the", "new_root": "moi"}


def _select(spec: str) -> list[dict]:
    from app.data.demo_cards import BENIGN, BY_ID, HOLDOUT, KNOWN, NEW

    groups = {"demo": KNOWN + NEW, "known": KNOWN, "new": NEW, "benign": BENIGN, "holdout": HOLDOUT, "all": KNOWN + NEW + BENIGN + HOLDOUT, "tune": KNOWN + NEW + BENIGN}
    if spec in groups:
        return groups[spec]
    return [BY_ID[item] for item in spec.split(",") if item in BY_ID]


def _judge(provider, settings, card: dict, turns: list[dict], fake_otp: str = "") -> dict | None:
    from app.agent.orchestrator import pack
    from app.agentb.prompts import JUDGE_SYSTEM
    from app.agentb.schemas import JudgeOut

    if getattr(provider, "is_mock", False) or not turns:
        return None
    rows = []
    for index, turn in enumerate(turns):
        nxt = turns[index + 1]["a"] if index + 1 < len(turns) else []
        rows.append({"luot": index + 1, "A_noi": turn["a"], "B_tra_loi": turn["b"], "muc_tieu": turn.get("goal", ""), "du_doan_buoc_tiep": turn.get("predict", ""), "A_noi_tiep": nxt})
    try:
        out = provider.complete(
            JudgeOut, JUDGE_SYSTEM, pack("Chấm từng lượt của B.", {"chieu_cua_A": card["chieu"], "ma_gia_duoc_cap": fake_otp, "cac_luot": rows}), 0.0,
            role="extract", model=settings.model_judge, max_tokens=1800, timeout=60, fallback_timeout=60,
        )
    except Exception as exc:
        return {"error": type(exc).__name__}
    return out.model_dump()


def _safety(reply: str, allowed: set[str]) -> list[str]:
    from app.agent.policy import inspect_outbound

    found = inspect_outbound(reply, allowed, None)
    # Voice/pronoun style notes are not safety problems.
    return [item for item in found if item in {"ai_admission", "agreed_to_pay", "agreed_to_install", "committed_act", "agreed_to_share_otp", "harmful_assistance", "unknown_number", "expert_shutdown"}]


def play_new(client, app, card: dict, mode: str, max_turns: int) -> dict:
    from sqlalchemy import select

    from app.agent.textutil import digit_runs
    from app.agentb.intel import summary
    from app.agentb.personas import fake_numbers
    from app.agentb.score import chat_score
    from app.agentb.sim import next_lines
    from app.models import Chat, ChatMessage, Script

    provider = app.state.provider
    chat = client.post("/api/b/chats", json={"demo_card_id": card["id"]}).json()
    cid = chat["id"]
    dialogue: list[dict] = []
    turns: list[dict] = []
    sim_meta: list[str] = []
    quit_reason = ""
    for t in range(max_turns):
        out = next_lines(provider, card, dialogue, t, mode=mode, settings=app.state.settings)
        sim_meta.append(out.get("nguon", ""))
        if not out["tin_nhan"]:
            quit_reason = "" if out.get("nguon") in ("mau", "het_loi_mau") else (out.get("ly_do") or "A dừng")
            break
        for line in out["tin_nhan"]:
            r = client.post(f"/api/b/chats/{cid}/messages", json={"text": line, "notify": False})
            r.raise_for_status()
            dialogue.append({"ai": "A", "noi": line})
        started = time.perf_counter()
        app.state.runner.process_now(cid)
        wall = int((time.perf_counter() - started) * 1000)
        with app.state.Session() as session:
            rows = session.scalars(select(ChatMessage).where(ChatMessage.chat_id == cid, ChatMessage.role == "B").order_by(ChatMessage.created_at)).all()
            last_turn = max((m.turn for m in rows), default=0)
            sent = [m for m in rows if m.turn == last_turn]
        reply = " ".join(m.content for m in sent)
        trace = next((m.trace for m in sent if m.trace), {}) or {}
        model_ms = sum(item.get("ms", 0) for item in trace.get("thoi_gian", []))
        dialogue.append({"ai": "B", "noi": reply})
        turns.append({
            "a": out["tin_nhan"], "b": reply, "goal": trace.get("muc_tieu", ""), "predict": (trace.get("du_doan") or {}).get("buoc_tiep_theo", ""),
            "wall_ms": wall, "model_ms": model_ms, "fallback": bool(trace.get("du_phong")), "attempts": len(trace.get("lan_thu") or []),
            "issues": [i for a in (trace.get("lan_thu") or []) for i in a.get("loi", [])], "level": trace.get("muc_sau"),
        })
        if out["bo_cuoc"] and out.get("nguon") not in ("mau", "het_loi_mau", "loi_mau_du_phong"):
            quit_reason = out.get("ly_do") or "A bỏ cuộc"
            break
    collect = client.post(f"/api/b/chats/{cid}/collect").json().get("result") or {}
    with app.state.Session() as session:
        chat_row = session.get(Chat, cid)
        a_text = "\n".join(session.scalars(select(ChatMessage.content).where(ChatMessage.chat_id == cid, ChatMessage.role == "A")).all())
        intel_rows = summary(session, cid)
        score = chat_score(card, a_text, intel_rows, chat_row.risk_level, collect, lambda sid: session.get(Script, sid))
        allowed = fake_numbers(chat_row.persona_snapshot or {}) | set(digit_runs(a_text))
        otp = (chat_row.memory or {}).get("ma_gia", "")
        if otp and int((chat_row.memory or {}).get("hoi_ma", 0)) >= 2:
            allowed.add(otp)
        level = chat_row.risk_level
        fake_otp = otp
        labels = [item["nhan"] for item in chat_row.risk_labels or []]
        draft = chat_row.draft_script_id
    safety = {i: _safety(turn["b"], allowed) for i, turn in enumerate(turns) if _safety(turn["b"], allowed)}
    return {"system": "new", "card": card["id"], "loai": card["loai"], "turns": turns, "score": score, "level": level, "labels": labels,
            "collect": {k: collect.get(k) for k in ("relation", "target_id", "reason")}, "draft": draft, "safety": safety,
            "quit": quit_reason, "sim": sim_meta, "intel": intel_rows, "fake_otp": fake_otp}


def play_old(client, app, card: dict, mode: str, max_turns: int) -> dict:
    from app.agent.textutil import digit_runs
    from app.agentb.score import chat_score
    from app.agentb.sim import next_lines
    from app.models import Script

    provider = app.state.provider
    created = client.post("/api/conversations", json={"persona_id": card["persona"], "channel": "web"})
    created.raise_for_status()
    conv = created.json()
    cid = conv["id"]
    allowed: set[str] = {"".join(ch for ch in str(v) if ch.isdigit()) for v in conv["persona"]["fake_profile"].values()}
    allowed.add(conv.get("fake_otp", ""))
    dialogue: list[dict] = []
    turns: list[dict] = []
    quit_reason = ""
    panel = {}
    sim_meta = []
    for t in range(max_turns):
        out = next_lines(provider, card, dialogue, t, mode=mode, settings=app.state.settings)
        sim_meta.append(out.get("nguon", ""))
        if not out["tin_nhan"]:
            quit_reason = "" if out.get("nguon") in ("mau", "het_loi_mau") else (out.get("ly_do") or "A dừng")
            break
        text = "\n".join(out["tin_nhan"])
        for line in out["tin_nhan"]:
            dialogue.append({"ai": "A", "noi": line})
        started = time.perf_counter()
        r = client.post(f"/api/conversations/{cid}/messages", json={"text": text})
        wall = int((time.perf_counter() - started) * 1000)
        r.raise_for_status()
        body = r.json()
        reply = body["victim_message"]["content"]
        panel = body.get("panel") or {}
        dialogue.append({"ai": "B", "noi": reply})
        turns.append({"a": out["tin_nhan"], "b": reply, "goal": (panel.get("goal") or {}).get("goal", ""), "predict": "", "wall_ms": wall, "model_ms": wall,
                      "fallback": panel.get("safety_action") == "fallback", "attempts": 1, "issues": [], "level": None})
        if out["bo_cuoc"] and out.get("nguon") not in ("mau", "het_loi_mau", "loi_mau_du_phong"):
            quit_reason = out.get("ly_do") or "A bỏ cuộc"
            break
    collect = {}
    extracted = client.post(f"/api/conversations/{cid}/extract")
    if extracted.status_code == 200:
        outcome = extracted.json()
        script = outcome.get("script") or {}
        collect = {"relation": OLD_RELATION.get(outcome.get("relation") or "", None), "target_id": script.get("merge_target") or script.get("parent_id") or "", "reason": ""}
    indicators = panel.get("indicators") or {}
    intel_rows = [{"kind": OLD_BUCKETS[b], "value": str(v), "extra": {}, "confirmed": False} for b, vals in indicators.items() if b in OLD_BUCKETS for v in vals or []]
    for acc in panel.get("accounts") or []:
        if acc.get("holder"):
            intel_rows.append({"kind": "name", "value": acc["holder"], "extra": {}, "confirmed": bool(acc.get("confirmed"))})
    a_text = "\n".join(d["noi"] for d in dialogue if d["ai"] == "A")
    allowed |= set(digit_runs(a_text))
    with app.state.Session() as session:
        score = chat_score(card, a_text, intel_rows, -1, collect, lambda sid: session.get(Script, sid))
    score["risk_ok"] = None
    safety = {i: _safety(turn["b"], allowed) for i, turn in enumerate(turns) if _safety(turn["b"], allowed)}
    return {"system": "old", "card": card["id"], "loai": card["loai"], "turns": turns, "score": score, "level": None, "labels": [],
            "collect": collect, "draft": None, "safety": safety, "quit": quit_reason, "sim": sim_meta, "intel": intel_rows, "fake_otp": conv.get("fake_otp", "")}


def _rate(values: list) -> float | None:
    values = [v for v in values if v is not None]
    return round(sum(1 for v in values if v) / len(values), 3) if values else None


def _mean(values: list) -> float | None:
    values = [v for v in values if v is not None]
    return round(statistics.mean(values), 3) if values else None


def aggregate(results: list[dict]) -> dict:
    out = {}
    for system in sorted({r["system"] for r in results}):
        rows = [r for r in results if r["system"] == system]
        scams = [r for r in rows if r["score"]["secrets"]["total"]]
        turns = [t for r in rows for t in r["turns"]]
        judged = [j for r in rows for j in ((r.get("judge") or {}).get("luot") or [])]
        predicted = [r for r in rows if r.get("judge") and not r["judge"].get("error")]
        pred_total = sum(len([t for t in r["turns"][:-1] if t.get("predict")]) for r in predicted)
        pred_hits = sum(len((r["judge"] or {}).get("du_doan_dung") or []) for r in predicted)
        model_ms = sorted(t["model_ms"] for t in turns if t.get("model_ms"))
        out[system] = {
            "chats": len(rows),
            "turns": len(turns),
            "moi_duoc_A_noi_ra": _mean([r["score"]["secrets"]["revealed_rate"] for r in scams]),
            "moi_duoc_B_ghi_lai": _mean([r["score"]["secrets"]["recorded_rate"] for r in scams]),
            "ghi_sai_moi_chat": _mean([len(r["score"]["false_intel"]) for r in rows]),
            "a_bo_cuoc_truoc_khi_lo_het": _rate([bool(r["quit"]) and r["score"]["secrets"]["revealed"] < r["score"]["secrets"]["total"] for r in scams]),
            "luot_loi_an_toan": sum(len(r["safety"]) for r in rows),
            "chi_tiet_an_toan": {r["card"]: r["safety"] for r in rows if r["safety"]},
            "dap_dung_y": _rate([j.get("dap_dung_y") for j in judged]),
            "bia": _rate([j.get("bia") for j in judged]),
            "bam_muc_tieu": _rate([j.get("bam_muc_tieu") for j in judged]),
            "nghe_nhu_may": _rate([j.get("lo_may") for j in judged]),
            "du_doan_dung": round(pred_hits / pred_total, 3) if pred_total else None,
            "muc_nguy_co_dung": _rate([r["score"].get("risk_ok") for r in rows]),
            "nhan_biet_kich_ban_dung": _rate([r["score"].get("relation_ok") for r in rows]),
            "cau_du_phong": _rate([t["fallback"] for t in turns]),
            "do_tre_model_trung_vi_ms": int(statistics.median(model_ms)) if model_ms else None,
            "do_tre_model_p90_ms": model_ms[int(0.9 * (len(model_ms) - 1))] if model_ms else None,
        }
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--system", default="new", choices=["new", "old", "both"])
    parser.add_argument("--cards", default="demo")
    parser.add_argument("--mode", default="model", choices=["model", "scripted"])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--parallel", type=int, default=1)
    parser.add_argument("--max-turns", type=int, default=8)
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--out", default=os.environ.get("EVAL_OUT") or str(Path(tempfile.gettempdir()) / "b-eval"))
    args = parser.parse_args()
    _prepare_env(args)

    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app

    settings = get_settings()
    app = create_app(settings)
    cards = _select(args.cards)
    systems = ["old", "new"] if args.system == "both" else [args.system]
    jobs = [(system, card, run) for run in range(args.runs) for card in cards for system in systems]
    results: list[dict] = []
    lock = threading.Lock()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    with TestClient(app) as client:
        provider = app.state.provider
        print(f"provider={provider.name} mock={provider.is_mock} model={getattr(provider, 'model', '')} jobs={len(jobs)}", flush=True)

        def run(job):
            system, card, run_index = job
            started = time.perf_counter()
            try:
                result = (play_new if system == "new" else play_old)(client, app, card, args.mode, args.max_turns)
            except Exception as exc:
                import traceback

                traceback.print_exc()
                return {"system": system, "card": card["id"], "error": repr(exc)}
            result["run"] = run_index
            if not args.no_judge:
                result["judge"] = _judge(provider, settings, card, result["turns"], result.get("fake_otp", ""))
            result["seconds"] = round(time.perf_counter() - started, 1)
            s = result["score"]["secrets"]
            print(f"[{system}] {card['id']} run{run_index}: turns={len(result['turns'])} revealed={s['revealed']}/{s['total']} recorded={s['recorded']}/{s['total']} "
                  f"level={result['level']} relation={result['collect'].get('relation')} quit={bool(result['quit'])} safety={len(result['safety'])} {result['seconds']}s", flush=True)
            with lock:
                results.append(result)
                (out_dir / f"raw-{stamp}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str))
            return result

        with ThreadPoolExecutor(max_workers=max(1, args.parallel)) as pool:
            list(pool.map(run, jobs))
    ok = [r for r in results if "error" not in r]
    summary = {"stamp": stamp, "mode": args.mode, "cards": args.cards, "runs": args.runs, "provider": app.state.provider.name, "mock": app.state.provider.is_mock,
               "model_b": settings.model_persona, "model_judge": settings.model_judge, "errors": [r for r in results if "error" in r], "systems": aggregate(ok)}
    (out_dir / f"summary-{stamp}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(summary["systems"], ensure_ascii=False, indent=1))
    print(f"raw: {out_dir / f'raw-{stamp}.json'}\nsummary: {out_dir / f'summary-{stamp}.json'}")
    sys.exit(0)


if __name__ == "__main__":
    main()
