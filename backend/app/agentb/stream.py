"""Stream B's single call and release the reply as soon as `tra_loi` is complete.

The model is asked for the keys in this order: hanh_vi, muc_tieu, tra_loi, then
du_doan, rut_nhan, thong_tin_moi, tu_nhan, goi_toi_la. The behaviour labels act
as B's thinking before the reply; everything after the reply finishes in the
background and is folded in at commit (turn.finish_analysis). Measured on real
contexts (02/12/2026): reply ready at a median 6.1 s instead of 8.9 s.

Any streaming problem returns None and the caller falls back to the normal call.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from concurrent.futures import Future

import httpx

from app.agent.textutil import pack
from app.agentb.prompts import B_SYSTEM
from app.agentb.schemas import BTurn
from app.llm.openai_provider import parse_structured, schema_hint

log = logging.getLogger(__name__)

ORDER = (
    "Trả JSON với thứ tự khóa đúng như sau: hanh_vi, muc_tieu, tra_loi, du_doan, rut_nhan, thong_tin_moi, tu_nhan, goi_toi_la. "
    "Nghĩ về hành vi của A trước, rồi mới viết câu trả lời."
)
_REPLY = re.compile(r'"tra_loi"\s*:\s*"((?:[^"\\]|\\.)*)"')
_GOAL = re.compile(r'"muc_tieu"\s*:\s*"((?:[^"\\]|\\.)*)"')
_ANALYSIS_KEYS = ("hanh_vi", "rut_nhan", "thong_tin_moi", "du_doan", "tu_nhan", "goi_toi_la")


def _unescape(raw: str) -> str:
    try:
        return json.loads(f'"{raw}"')
    except ValueError:
        return raw


class StreamedTurn:
    def __init__(self) -> None:
        self.reply_ready = threading.Event()
        self.reply: dict | None = None
        self.analysis: Future = Future()


def start(settings, context: dict) -> StreamedTurn | None:
    from app.llm.factory import router_api_key

    key = router_api_key(settings)
    if not key:
        return None
    model = (getattr(settings, "b_model", "") or settings.model_persona or settings.openai_model).strip()
    url = settings.openai_base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "temperature": float(getattr(settings, "b_temperature", 0.6)),
        "max_tokens": 900,
        "stream": True,
        "messages": [
            {"role": "system", "content": f"{B_SYSTEM}\n\n{schema_hint(BTurn)}\n{ORDER}"},
            {"role": "user", "content": pack("Viết lượt kế tiếp của bạn.", context)},
        ],
    }
    result = StreamedTurn()
    timeout = float(getattr(settings, "b_timeout", 20))

    def run() -> None:
        started = time.perf_counter()
        buffer = ""
        try:
            with httpx.Client(timeout=httpx.Timeout(timeout, connect=10)) as client:
                with client.stream("POST", url, json=payload, headers={"Authorization": f"Bearer {key}"}) as response:
                    if response.status_code >= 400:
                        raise RuntimeError(f"router {response.status_code}")
                    for line in response.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            delta = json.loads(data)["choices"][0]["delta"].get("content") or ""
                        except (ValueError, KeyError, IndexError, TypeError):
                            continue
                        buffer += delta
                        if result.reply is None:
                            match = _REPLY.search(buffer)
                            if match:
                                goal = _GOAL.search(buffer)
                                result.reply = {
                                    "tra_loi": _unescape(match.group(1)),
                                    "muc_tieu": _unescape(goal.group(1)) if goal else "tu_nhien",
                                    "ms": int((time.perf_counter() - started) * 1000),
                                }
                                result.reply_ready.set()
                                if time.perf_counter() - started > timeout:
                                    break
            full = parse_structured(BTurn, buffer).model_dump()
            result.analysis.set_result({"out": {k: full.get(k) for k in _ANALYSIS_KEYS}, "ms": int((time.perf_counter() - started) * 1000)})
        except Exception as exc:  # network, router error, broken JSON: the caller falls back
            log.warning("Stream của B lỗi: %s", type(exc).__name__)
            if not result.analysis.done():
                result.analysis.set_result({"out": None, "ms": int((time.perf_counter() - started) * 1000), "loi": type(exc).__name__})
        finally:
            result.reply_ready.set()

    threading.Thread(target=run, name="b-stream", daemon=True).start()
    return result
