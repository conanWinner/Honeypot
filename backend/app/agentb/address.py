"""How B refers to itself and to A (xưng hô), decided in code, not left to the model.

Vietnamese address terms carry age and gender. A scammer who writes "Chào chị"
has decided B is a woman older than them; B must then say "chị ... em", never
call A "chị" back. The model got this wrong (02/12/2026 demo: A wrote "chị",
B answered "Tôi hiểu rồi, chị"), so:

1. detect() reads A's messages for the term A uses for B and the term A uses for
   itself.
2. plan() turns that and the persona card into one pair: toi_xung (B's word for
   itself) and goi_A (B's word for A). The generic card ("linh_hoat") takes on
   the age and gender A implies; a fixed card keeps its identity and only follows
   A when the term fits its gender and roughly its age.
3. The pair is locked in chat memory once A has addressed B, so it does not drift.
4. check() flags replies that use any other address word, so the turn is redone.
"""

from __future__ import annotations

import re

KIN = ("ông", "bà", "bác", "chú", "cô", "anh", "chị", "em", "cháu", "bạn")

# term A uses for B -> (gender it implies, typical age)
_ROLE = {
    "ông": ("nam", 67), "bà": ("nữ", 67), "bác": ("", 60), "chú": ("nam", 52), "cô": ("nữ", 50),
    "anh": ("nam", 36), "chị": ("nữ", 40), "em": ("", 24), "cháu": ("", 19), "bạn": ("", 28),
}
_OLDER = {"ông", "bà", "bác", "chú", "cô"}

# Identity the generic card takes on, keyed by the term A uses for it.
_FLEX = {
    "ông": {"gioi": "nam", "tuoi": 67, "ten": "Sáu", "ho_ten": "Nguyễn Văn Sáu", "nghe": "về hưu, ở nhà trông cháu"},
    "bà": {"gioi": "nữ", "tuoi": 68, "ten": "Lụa", "ho_ten": "Trần Thị Lụa", "nghe": "về hưu, ở nhà trông cháu"},
    "bác": {"tuoi": 60},
    "chú": {"gioi": "nam", "tuoi": 52, "ten": "Hùng", "ho_ten": "Lê Văn Hùng", "nghe": "chạy xe công nghệ"},
    "cô": {"gioi": "nữ", "tuoi": 52},
    "anh": {"gioi": "nam", "tuoi": 38, "ten": "Tuấn", "ho_ten": "Phạm Văn Tuấn", "nghe": "thợ sửa xe máy"},
    "chị": {"gioi": "nữ", "tuoi": 45},
    "em": {"tuoi": 24, "nghe": "nhân viên bán hàng"},
    "cháu": {"tuoi": 19, "nghe": "sinh viên năm nhất"},
    "bạn": {"tuoi": 27},
}

_W = r"(?<![\wÀ-ỹ])"  # word start that also works for Vietnamese letters
_E = r"(?![\wÀ-ỹ])"
_GENERIC = re.compile(r"(?i)(anh\s*/\s*chị|chị\s*/\s*anh|anh\s+chị|quý\s+khách|ông\s*/\s*bà|ông\s+bà|cô\s*/\s*chú|cô\s+chú|bác\s*/\s*cô)")
_BEFORE = r"(chào|thưa|alo|a\s*lô|dạ|vâng|mời|cảm\s+ơn|cám\s+ơn|báo|nhắc|giúp|cho|của|với|hỏi|gửi|nhờ|giùm|hộ|xin\s+lỗi|là)"
_AFTER = (
    r"(ơi|ạ|nhé|nha|vui\s+lòng|cần|phải|cài|chuyển|bấm|nhấn|làm|đọc|gửi|kiểm\s+tra|xác\s+nhận|đã|có|cứ|yên\s+tâm|đừng|nên|hãy|"
    r"tải|mở|nhận|đăng|cung\s+cấp|sẽ|bị|được|vào|chụp|quét|điền|nhập|lưu|ghi|thanh\s+toán|nộp|đóng|chọn|xem|đợi|chờ|giữ|báo|nhắn|liên\s+hệ|muốn|thử|đang|chưa)"
)
_SELF_VERBS = r"(là|bên|ở|gọi|nhắn|từ|thuộc|làm\s+ở|xin\s+phép|đây|tên|thay\s+mặt|đang\s+gọi|phụ\s+trách|hỗ\s+trợ|hướng\s+dẫn)"
_NOT_ADDRESS = r"(bè|trai|gái|họ|ruột|dâu|rể|giáo|ấy|kia|nhà\s+bên|hàng\s+xóm|tôi|mình)"


def _clean(text: str) -> str:
    return _GENERIC.sub(" ", text or "")


def detect(a_text: str) -> dict:
    """Term A uses for B (goi_B) and for itself (A_xung), or '' when unclear."""
    text = _clean(a_text)
    a_self = ""
    sentences = [s.strip() for s in re.split(r"[.!?\n]+", text) if s.strip()]
    for sentence in sentences:
        match = re.search(rf"(?i)(?:^|,)\s*(?:dạ|alo|a\s*lô|xin\s+chào|chào\s+\w+)?[,\s]*(em|anh|chị|tôi|mình|cháu|con)\s+{_SELF_VERBS}{_E}", sentence)
        if match:
            a_self = match.group(1).lower()
            break
    scores: dict[str, int] = {}
    first: dict[str, int] = {}
    for term in KIN:
        if term == a_self:
            continue
        patterns = (
            rf"(?i){_W}{_BEFORE}\s+{term}{_E}(?!\s+{_NOT_ADDRESS}{_E})",
            rf"(?i){_W}{term}\s+{_AFTER}{_E}",
            rf"(?i),\s*{term}\s*[?.!…]*\s*$",
            rf"(?i)(^|[.!?\n]\s*){term}{_E}(?!\s+{_NOT_ADDRESS}{_E})",
        )
        hits = [m.start() for pattern in patterns for m in re.finditer(pattern, text, re.M)]
        if hits:
            scores[term] = len(hits)
            first[term] = min(hits)
    goi_b = ""
    if scores:
        goi_b = max(scores, key=lambda t: (scores[t], -first[t]))
    return {"goi_B": goi_b, "A_xung": a_self}


def _single(term: str) -> str:
    """'Anh/chị', 'Tôi' -> one lowercase word or ''."""
    words = re.split(r"[\s/,]+", (term or "").strip().lower())
    word = words[0] if words else ""
    return word if word in KIN or word in ("tôi", "mình") else ""


def _gender_from_name(name: str) -> str:
    if re.search(r"(?i)\bthị\b", name or ""):
        return "nữ"
    if re.search(r"(?i)\bvăn\b", name or ""):
        return "nam"
    return ""


def is_flexible(profile: dict, persona_id: str = "") -> bool:
    from app.agentb.personas import DEFAULT_ID

    return bool(profile.get("linh_hoat")) or persona_id == DEFAULT_ID


def adapt_profile(profile: dict, goi_b: str) -> dict:
    """Generic card: become the person A thinks it is talking to."""
    change = _FLEX.get(goi_b)
    if not change:
        return profile
    card = dict(profile)
    fake = dict(card.get("thong_tin_gia") or {})
    for key, value in change.items():
        if key == "ho_ten":
            fake["ho_ten"] = value
        else:
            card[key] = value
    card["thong_tin_gia"] = fake
    return card


def _fits(profile: dict, term: str) -> bool:
    gender, age = _ROLE.get(term, ("", 0))
    own_gender = (profile.get("gioi") or "").strip().lower()
    if gender and own_gender and gender != own_gender:
        return False
    try:
        own_age = int(profile.get("tuoi") or 0)
    except (TypeError, ValueError):
        own_age = 0
    return not own_age or not age or abs(own_age - age) <= 22


def _address_for_a(me: str, a_self: str, a_name: str, profile: dict) -> tuple[str, bool]:
    """B's word for A given B's own word. Returns (word, guessed)."""
    if me in ("ông", "bà"):
        return (a_self if a_self in ("cháu", "con", "em") else "cháu"), False
    if me in ("bác", "chú", "cô"):
        return (a_self if a_self in ("cháu", "em") else "cháu"), False
    if me in ("anh", "chị"):
        return "em", False
    if me == "bạn" or me == "mình" and a_self in ("mình", "bạn", ""):
        return "bạn", a_self == ""
    # B is younger or neutral: A's own word, A's name, then the card.
    if a_self in ("anh", "chị", "cô", "chú", "bác", "ông", "bà", "em", "cháu"):
        return a_self, False
    gender = _gender_from_name(a_name)
    if gender:
        return ("chị" if gender == "nữ" else "anh"), False
    card = _single(profile.get("goi_nguoi_la", ""))
    if card and card not in ("tôi", "mình", me):
        return card, True
    return "anh", True


def plan(profile: dict, persona_id: str, a_text: str, memory: dict, a_name: str = "", model_hint: str = "") -> tuple[dict, dict]:
    """Return (plan, profile_for_this_turn). plan = {toi_xung, goi_A, goi_B, ly_do, khoa, doan}."""
    locked = memory.get("xung_ho") or {}
    if locked.get("khoa"):
        card = adapt_profile(profile, locked.get("goi_B", "")) if is_flexible(profile, persona_id) else profile
        if locked.get("doan") and _gender_from_name(a_name) and locked["toi_xung"] in ("em", "cháu", "tôi"):
            word, guessed = _address_for_a(locked["toi_xung"], locked.get("A_xung", ""), a_name, card)
            locked = {**locked, "goi_A": word, "doan": guessed}
        return locked, card
    seen = detect(a_text)
    goi_b = seen["goi_B"] or _single(model_hint)
    if goi_b in ("tôi", "mình"):
        goi_b = ""
    a_self = seen["A_xung"]
    flexible = is_flexible(profile, persona_id)
    card = adapt_profile(profile, goi_b) if (flexible and goi_b) else profile
    own = _single(card.get("xung_ho", "")) or "tôi"
    if goi_b and (flexible or _fits(card, goi_b)):
        me = "mình" if goi_b == "bạn" else goi_b
        why = f"A gọi B là '{goi_b}'"
    else:
        me = own
        why = f"theo hồ sơ (A gọi '{goi_b}' không hợp tuổi/giới)" if goi_b else "theo hồ sơ (A chưa gọi B)"
    you, guessed = _address_for_a(me, a_self, a_name, card)
    out = {"toi_xung": me, "goi_A": you, "goi_B": goi_b, "A_xung": a_self, "ly_do": why, "khoa": bool(goi_b), "doan": guessed}
    card = dict(card)
    card["xung_ho"], card["goi_nguoi_la"] = me, you
    return out, card


def check(reply: str, plan_: dict) -> list[str]:
    """Address words the reply must not use under this plan."""
    me, you = plan_.get("toi_xung", ""), plan_.get("goi_A", "")
    if not me or not you:
        return []
    body = reply or ""
    issues = []
    allowed = {me, you}
    for term in KIN:
        if term in allowed:
            continue
        pattern = rf"(?i){_W}{term}{_E}(?!\s+{_NOT_ADDRESS}{_E})"
        if re.search(pattern, body) and not re.search(rf"(?i){_W}(con|nhà|của\s+tôi|bố|mẹ|vợ|chồng)\s+{term}{_E}", body):
            issues.append(f"xung_ho_sai:{term}")
            break
    if me not in ("tôi", "mình") and re.search(rf"(?i){_W}tôi{_E}", body):
        issues.append("xung_ho_tron:tôi")
    return issues


def feedback_note(plan_: dict) -> str:
    return f"Xưng hô bắt buộc: tự xưng '{plan_['toi_xung']}', gọi A là '{plan_['goi_A']}'. Không dùng từ xưng hô nào khác, không gọi A bằng từ A dùng để gọi bạn."
