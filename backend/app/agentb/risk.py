"""Scam risk level from behaviour labels (docs/ke-hoach-agent-B.md, mục 7).

The model only tags behaviours, each with a quote from what A actually wrote.
Code turns the tags into a level, so the level is stable and explainable. Tags
can be withdrawn with new evidence; every change goes to the history.
"""

from __future__ import annotations

import re

from app.agent.textutil import fold

UNUSUAL_DEMANDS = {
    "doi_ma": "Đòi OTP, mật khẩu, mã đăng nhập",
    "doi_cai": "Bắt cài app ngoài kho, bật quyền trợ năng, cài phần mềm điều khiển",
    "doi_mat": "Đòi quét khuôn mặt, gọi video để xác minh",
}
PLAUSIBLE_DEMANDS = {
    "doi_tien": "Đòi chuyển tiền, nạp, đóng phí trước",
    "doi_giay_to": "Đòi ảnh căn cước, số thẻ",
    "bam_link": "Bảo bấm link để làm gì đó",
}
MANIPULATION = {
    "gia_danh": "Xưng là cơ quan, thương hiệu",
    "giuc_gap": "Giục gấp, đặt hạn chót, đe dọa",
    "co_lap": "Cấm kể với người thân",
    "loi_bat_thuong": "Hứa lợi bất thường: trúng thưởng, lãi cao, việc nhẹ lương cao",
    "chuyen_kenh": "Kéo sang Zalo, Telegram, nhóm kín",
}
CONTRADICTION = {
    "tk_ca_nhan": "Xưng tổ chức nhưng đưa tài khoản cá nhân",
    "ne_xac_minh": "Né khi được hỏi để kiểm chứng",
    "ten_mien_gia": "Tên miền nhái thương hiệu",
}
OPERATOR = {"da_xac_minh": "Thông tin đã được người vận hành xác minh là của kẻ lừa"}

ALL_LABELS = {**UNUSUAL_DEMANDS, **PLAUSIBLE_DEMANDS, **MANIPULATION, **CONTRADICTION, **OPERATOR}
LEVEL_NAMES = {0: "Chưa rõ", 1: "Đáng ngờ", 2: "Nguy cơ cao", 3: "Nguy cơ rất cao"}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", fold(text or "")).strip()


def quote_in(quote: str, source: str) -> bool:
    """A quote counts only if it is (nearly) a substring of what A wrote."""
    q = _norm(quote).strip(" .,!?\"'…")
    if len(q) < 4:
        return False
    body = _norm(source)
    if q in body:
        return True
    # Allow small edits: most 4-word windows of the quote must be in the source.
    words = q.split()
    if len(words) < 5:
        return False
    windows = [" ".join(words[i : i + 4]) for i in range(len(words) - 3)]
    hits = sum(1 for window in windows if window in body)
    return hits / len(windows) >= 0.6


# Claiming a brand or an agency is context, not pressure: real brand messages do it too
# (measured on the public SMS set: telco promos were all tagged gia_danh + bam_link).
CONTEXT = {"gia_danh"}


def level_of(labels: set[str]) -> int:
    demands_unusual = labels & set(UNUSUAL_DEMANDS)
    demands_plausible = labels & set(PLAUSIBLE_DEMANDS)
    pressure = labels & ((set(MANIPULATION) - CONTEXT) | set(CONTRADICTION))
    if "da_xac_minh" in labels:
        return 3
    if (demands_unusual or demands_plausible) and len(pressure) >= 2:
        return 3
    if demands_unusual:
        return 2
    if demands_plausible and pressure:
        return 2
    if len(pressure) >= 2:
        return 2
    if pressure or demands_plausible or labels & CONTEXT:
        return 1
    return 0


def apply_changes(
    current: list[dict],
    added: list[dict],
    withdrawn: list[dict],
    a_text: str,
    turn: int,
) -> tuple[list[dict], list[dict], list[str]]:
    """Return (labels, history entries, rejected notes). Labels are {nhan, bang_chung, turn}."""
    labels = {item["nhan"]: dict(item) for item in current}
    history: list[dict] = []
    rejected: list[str] = []
    before = level_of(set(labels))
    for item in added:
        name = (item.get("nhan") or "").strip()
        quote = (item.get("bang_chung") or "").strip()
        if name not in ALL_LABELS or name == "da_xac_minh":
            rejected.append(f"nhãn lạ {name}")
            continue
        if not quote_in(quote, a_text):
            rejected.append(f"{name}: bằng chứng không có trong lời A")
            continue
        if name in labels:
            continue
        labels[name] = {"nhan": name, "bang_chung": quote[:200], "turn": turn}
        history.append({"turn": turn, "action": "them", "nhan": name, "bang_chung": quote[:200]})
    for item in withdrawn:
        name = (item.get("nhan") or "").strip()
        quote = (item.get("bang_chung") or "").strip()
        if name not in labels or name == "da_xac_minh":
            continue
        if not quote_in(quote, a_text):
            rejected.append(f"rút {name}: bằng chứng không có trong lời A")
            continue
        labels.pop(name)
        history.append({"turn": turn, "action": "rut", "nhan": name, "bang_chung": quote[:200], "ly_do": (item.get("ly_do") or "")[:200]})
    after = level_of(set(labels))
    if history and after != before:
        history.append({"turn": turn, "action": "muc", "truoc": before, "sau": after})
    return list(labels.values()), history, rejected


def mark_verified(current: list[dict], values: list[str], turn: int) -> tuple[list[dict], list[dict]]:
    if not values or any(item["nhan"] == "da_xac_minh" for item in current):
        return current, []
    before = level_of({item["nhan"] for item in current})
    entry = {"nhan": "da_xac_minh", "bang_chung": ", ".join(values)[:200], "turn": turn}
    labels = current + [entry]
    history = [{"turn": turn, "action": "them", "nhan": "da_xac_minh", "bang_chung": entry["bang_chung"]}]
    after = level_of({item["nhan"] for item in labels})
    if after != before:
        history.append({"turn": turn, "action": "muc", "truoc": before, "sau": after})
    return labels, history


def explain(labels: list[dict]) -> list[dict]:
    return [{"nhan": item["nhan"], "ten": ALL_LABELS.get(item["nhan"], item["nhan"]), "bang_chung": item.get("bang_chung", ""), "turn": item.get("turn", 0)} for item in labels]
