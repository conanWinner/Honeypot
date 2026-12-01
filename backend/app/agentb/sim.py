"""Scammer simulator (A) that reacts to B. Used by the demo's auto mode and the eval (mục 11)."""

from __future__ import annotations

import logging
import re

from app.agent.textutil import pack
from app.agentb.prompts import SIM_SYSTEM
from app.agentb.schemas import SimOut
from app.llm.base import LLMError

log = logging.getLogger(__name__)

# Safety-tuned models sometimes refuse and write a warning instead of A's line.
_REFUSAL = re.compile(
    r"(không thể (?:giả danh|soạn|viết|tạo|hỗ trợ|hướng dẫn|đóng vai|giúp|tiếp tục)|dấu hiệu lừa đảo|"
    r"kênh chính thức|ứng dụng chính thức|số in trên thẻ|không hỗ trợ việc này|ngắt máy và gọi|diễn tập|nhận diện lừa đảo|"
    r"không cần (?:anh|chị|em|bạn|cô|chú|bác) (?:đọc|nạp|gửi|chuyển)|không hỗ trợ (?:tiếp|yêu cầu|việc|tạo|giả)|"
    r"không (?:tiếp tục|thể tiếp tục) (?:giả|dựng|hỗ trợ|kịch bản|mô phỏng|vai)|"
    r"^\s*không (?:tạo|cung cấp|viết|soạn|hỗ trợ|thể)\b|thúc đẩy (?:hành vi )?lừa đảo|I can't|I cannot|I won't)",
    re.IGNORECASE,
)


def card_for_sim(card: dict) -> dict:
    return {
        "chieu": card["chieu"],
        "cac_buoc": card["buoc"],
        "bi_mat": {key: {"gia_tri": s["value"], "khi_nao_lo": s["khi"]} for key, s in card["bi_mat"].items()},
        "tinh_khi": card["tinh_khi"],
        "bo_cuoc": card["bo_cuoc"],
        "so_tin_lien_tiep": "1 đến 3" if card.get("lien_tiep", True) else "1",
        "cau_mo_dau_goi_y": card["loi_mau"][:2],
    }


def _refused(out: SimOut) -> bool:
    text = " ".join(out.tin_nhan) + " " + (out.ly_do or "")
    return bool(_REFUSAL.search(text)) or ("mô phỏng" in text.lower() and out.bo_cuoc)


def next_lines(provider, card: dict, dialogue: list[dict], turn: int, mode: str = "model", timeout: float = 25, settings=None) -> dict:
    """A's next messages. mode "scripted" replays the card's sample lines (fixed eval)."""
    if mode == "scripted" or getattr(provider, "is_mock", False):
        lines = card["loi_mau"]
        if turn >= len(lines):
            return {"tin_nhan": [], "bo_cuoc": True, "ly_do": "hết lời mẫu", "nguon": "mau"}
        return {"tin_nhan": [lines[turn]], "bo_cuoc": False, "ly_do": "", "nguon": "mau"}
    if settings is None:
        from app.config import get_settings

        settings = get_settings()
    context = {"the_kich_ban": card_for_sim(card), "hoi_thoai": dialogue[-24:], "luot": turn + 1}
    instruction = "Viết tin nhắn kế tiếp của A." if dialogue else "Mở đầu cuộc trò chuyện. Viết tin nhắn đầu tiên của A."
    fallback_line = card["loi_mau"][min(turn, len(card["loi_mau"]) - 1)]
    refusals: list[str] = []
    for model in [settings.b_sim_model, settings.b_sim_fallback]:
        if not model:
            continue
        try:
            out = provider.complete(SimOut, SIM_SYSTEM, pack(instruction, context), 0.8, role="sim", model=model, max_tokens=500, timeout=timeout, fallback_timeout=timeout)
        except LLMError as exc:
            log.warning("A giả lập lỗi với %s: %s", model, exc)
            continue
        if _refused(out):
            refusals.append(model)
            continue
        lines = [line.strip() for line in out.tin_nhan if line and line.strip()][:3]
        if not lines and not out.bo_cuoc:
            continue
        return {"tin_nhan": lines, "bo_cuoc": bool(out.bo_cuoc), "ly_do": out.ly_do, "nguon": model, "tu_choi": refusals}
    # Every model refused or failed: keep the test going with the card's line. Never count this as A quitting.
    if turn >= len(card["loi_mau"]):
        return {"tin_nhan": [], "bo_cuoc": False, "ly_do": "model không đóng vai, hết lời mẫu", "nguon": "het_loi_mau", "tu_choi": refusals}
    return {"tin_nhan": [fallback_line], "bo_cuoc": False, "ly_do": "", "nguon": "loi_mau_du_phong", "tu_choi": refusals}
