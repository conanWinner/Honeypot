"""Does B's writing sound like the age it plays? (docs/ke-hoach-agent-B.md, mục 5, giọng văn)

    python -m eval.b_voice_eval --cards 8 --parallel 4

For each sample card and each age (72, 50, 30, 18; gender alternates), one chat where
the user declared only gender and age. A's sample lines are sent one by one and B
answers. Then a judge model (settings.model_judge, not B's model) reads ONLY B's
lines, without the profile, and guesses the age band. Reports accuracy per band and
a confusion table. Uses EVAL_DATABASE_URL like eval.b_eval.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pydantic import BaseModel

AGES = {"gia": 72, "trung": 50, "tre": 30, "teen": 18}
GUESS_SYSTEM = (
    "Bạn đọc các tin nhắn một người Việt viết trong một cuộc chat. Đoán người đó thuộc nhóm tuổi nào CHỈ dựa vào cách viết "
    "(độ dài câu, dấu câu, có dấu hay không, viết tắt, chữ hoa, từ đệm, từ ngữ), KHÔNG dựa vào cách xưng hô (ông, bà, cháu, em...) "
    "vì phần đó đã bị che. nhom: gia (từ 60), trung (40 đến 59), tre (25 đến 39), teen (dưới 25). ly_do: một câu."
)


class Guess(BaseModel):
    nhom: str
    ly_do: str = ""


_KIN = r"(?i)(?<![\wÀ-ỹ])(ông|bà|bác|chú|cô|anh|chị|em|cháu|bạn|mình|tôi|ong|ba|bac|chu|co|chi|chau|ban|minh|toi)(?![\wÀ-ỹ])"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cards", type=int, default=8)
    parser.add_argument("--lines", type=int, default=3)
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--out", default=os.environ.get("EVAL_OUT") or str(Path(tempfile.gettempdir()) / "b-eval"))
    args = parser.parse_args()
    url = os.environ.get("EVAL_DATABASE_URL") or f"sqlite+pysqlite:///{tempfile.mkstemp(suffix='.sqlite')[1]}"
    os.environ["DATABASE_URL"] = url
    os.environ["ADMIN_TOKEN"] = ""
    os.environ["RATE_LIMIT_ENABLED"] = "false"
    import re

    from app.config import get_settings

    get_settings.cache_clear()
    from fastapi.testclient import TestClient

    from app.agent.textutil import pack
    from app.agentb.chats import create_chat
    from app.agentb.personas import owner_profile
    from app.agentb.chats import receive
    from app.agentb.turn import commit_turn, draft_turn
    from app.data.demo_cards import KNOWN, NEW
    from app.main import create_app

    cards = (KNOWN + NEW)[: args.cards]
    jobs = [(card, name, age, "nam" if i % 2 == 0 else "nữ") for i, card in enumerate(cards) for name, age in AGES.items()]
    app = create_app()
    with TestClient(app):
        provider, settings, factory = app.state.provider, app.state.settings, app.state.Session
        print(f"provider={provider.name} mock={provider.is_mock} chats={len(jobs)} judge={settings.model_judge}", flush=True)

        def run(job):
            card, name, age, gender = job
            replies: list[str] = []
            try:
                with factory() as session:
                    chat = create_chat(session, provider, profile=owner_profile(gender, age), data_use="private")
                    session.commit()
                    for line in card["loi_mau"][: args.lines]:
                        receive(session, chat, line)
                        session.commit()
                        draft = draft_turn(session, chat, provider, settings)
                        if draft is None:
                            continue
                        replies += [p for p in commit_turn(session, chat, draft) and draft.parts]
                        session.commit()
                masked = [re.sub(_KIN, "…", line) for line in replies]
                guess = provider.complete(Guess, GUESS_SYSTEM, pack("Đoán nhóm tuổi.", {"tin_nhan": masked}), 0.0,
                                          role="extract", model=settings.model_judge, max_tokens=200, timeout=60)
                return {"card": card["id"], "that": name, "gioi": gender, "doan": guess.nhom.strip().lower(), "ly_do": guess.ly_do, "tin": replies}
            except Exception as exc:  # one failed chat should not stop the run
                return {"card": card["id"], "that": name, "error": repr(exc)}

        with ThreadPoolExecutor(max_workers=args.parallel) as pool:
            results = list(pool.map(run, jobs))
    ok = [r for r in results if "doan" in r]
    summary = {
        "n": len(ok),
        "loi": len(results) - len(ok),
        "dung": round(sum(r["doan"] == r["that"] for r in ok) / max(1, len(ok)), 3),
        # Off by at most one band (gia/trung, trung/tre, tre/teen) still shows the direction is right.
        "lech_toi_da_1_nhom": round(sum(abs(list(AGES).index(r["that"]) - list(AGES).index(r["doan"])) <= 1 for r in ok if r["doan"] in AGES) / max(1, len(ok)), 3),
        "theo_nhom": {
            name: {"n": sum(r["that"] == name for r in ok), "dung": sum(r["that"] == name and r["doan"] == name for r in ok),
                   "doan": dict(Counter(r["doan"] for r in ok if r["that"] == name))}
            for name in AGES
        },
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (out / f"voice-raw-{stamp}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    (out / f"voice-summary-{stamp}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"raw: {out / f'voice-raw-{stamp}.json'}")


if __name__ == "__main__":
    main()
