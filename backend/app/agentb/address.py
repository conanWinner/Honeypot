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

# Identity the generic card takes on, keyed by the term A uses for it: (gender, age, job).
_FLEX = {
    "ông": ("nam", 67, "về hưu, ở nhà trông cháu"), "bà": ("nữ", 68, "về hưu, ở nhà trông cháu"),
    "bác": ("", 60, "về hưu, thỉnh thoảng bán hàng nhỏ"), "chú": ("nam", 52, "chạy xe công nghệ"),
    "cô": ("nữ", 52, "bán tạp hóa nhỏ đầu ngõ"), "anh": ("nam", 38, "thợ sửa xe máy"),
    "chị": ("nữ", 45, "bán tạp hóa nhỏ đầu ngõ"), "em": ("", 24, "nhân viên bán hàng"),
    "cháu": ("", 19, "sinh viên năm nhất"), "bạn": ("", 27, "nhân viên văn phòng"),
}
# Fake names that match gender and age, so the card never says "Thị" for a man.
_NAMES = {
    ("nam", "gia"): ("Sáu", "Nguyễn Văn Sáu"), ("nữ", "gia"): ("Lụa", "Trần Thị Lụa"),
    ("nam", "trung"): ("Hùng", "Lê Văn Hùng"), ("nữ", "trung"): ("Hạnh", "Phạm Thị Hạnh"),
    ("nam", "tre"): ("Khang", "Trần Minh Khang"), ("nữ", "tre"): ("Ngọc", "Nguyễn Thị Ngọc"),
}
NEUTRAL_NAME = ("An", "Trần Minh An")
_SWAP = {"chị": "anh", "anh": "chị", "cô": "chú", "chú": "cô", "bà": "ông", "ông": "bà"}


def name_for(gender: str, age) -> tuple[str, str]:
    try:
        age = int(age or 0)
    except (TypeError, ValueError):
        age = 0
    band = "gia" if age >= 58 else "trung" if age >= 30 else "tre"
    return _NAMES.get((gender, band), NEUTRAL_NAME)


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


def _age(profile: dict) -> int:
    try:
        return int(profile.get("tuoi") or 0)
    except (TypeError, ValueError):
        return 0


def adapt_profile(profile: dict, goi_b: str) -> dict:
    """Generic card: become the person A thinks it is talking to."""
    if goi_b not in _FLEX:
        return profile
    gender, age, job = _FLEX[goi_b]
    gender = gender or (profile.get("gioi") or "")
    card = dict(profile)
    card.update({"gioi": gender, "tuoi": age, "nghe": job})
    card["ten"], full = name_for(gender, age)
    card["thong_tin_gia"] = {**(card.get("thong_tin_gia") or {}), "ho_ten": full}
    return card


def _fits(profile: dict, term: str) -> bool:
    gender, age = _ROLE.get(term, ("", 0))
    own_gender = (profile.get("gioi") or "").strip().lower()
    if gender and own_gender and gender != own_gender:
        return False
    own_age = _age(profile)
    return not own_age or not age or abs(own_age - age) <= 22


def _own_term(profile: dict, goi_b: str) -> str:
    """A fixed identity that A got wrong: the nearest term that fits it."""
    swapped = _SWAP.get(goi_b, goi_b)
    # Same position, other gender ("chị" -> "anh"), only when it also fits the age closely:
    # a 72-year-old woman called "chú" is "bà", not "cô".
    if swapped != goi_b and _fits(profile, swapped) and abs(_age(profile) - _ROLE[swapped][1]) <= 15:
        return swapped
    gender, age = (profile.get("gioi") or "").lower(), _age(profile)
    if not age:
        return "tôi"
    if age >= 58:
        return {"nam": "ông", "nữ": "bà"}.get(gender, "bác")
    if age >= 42:
        return {"nam": "chú", "nữ": "cô"}.get(gender, "tôi")
    if age >= 25:
        return {"nam": "anh", "nữ": "chị"}.get(gender, "tôi")
    return "em"


def _address_for_a(me: str, a_self: str, a_name: str, profile: dict) -> tuple[str, bool]:
    """B's word for A given B's own word. Returns (word, guessed); '' means do not address A yet."""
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
    if me == "em":
        return "anh", True
    return "", True


def plan(profile: dict, persona_id: str, a_text: str, memory: dict, a_name: str = "", model_hint: str = "") -> tuple[dict, dict]:
    """Return (plan, profile_for_this_turn).

    plan = {toi_xung, goi_A, goi_B, A_xung, ly_do, khoa, doan, dinh_chinh}. goi_A '' means
    B does not know who A is yet and should not address A with a kin word.
    """
    locked = memory.get("xung_ho") or {}
    if locked.get("khoa"):
        card = adapt_profile(profile, locked.get("goi_B", "")) if is_flexible(profile, persona_id) else profile
        if memory.get("da_dinh_chinh"):
            locked = {**locked, "dinh_chinh": ""}  # said once already; keep it until then
        if locked.get("doan"):
            # goi_A was a guess: A introducing itself ("Chị là Lan…") or its name settles it.
            a_self = detect(a_text)["A_xung"] or locked.get("A_xung", "")
            if a_self != locked.get("A_xung", "") or _gender_from_name(a_name):
                word, guessed = _address_for_a(locked["toi_xung"], a_self, a_name, card)
                if word:
                    locked = {**locked, "goi_A": word, "doan": guessed, "A_xung": a_self}
        card = {**card, "xung_ho": locked["toi_xung"], "goi_nguoi_la": locked["goi_A"]}
        return locked, card
    seen = detect(a_text)
    goi_b = seen["goi_B"] or _single(model_hint)
    if goi_b in ("tôi", "mình"):
        goi_b = ""
    a_self = seen["A_xung"]
    flexible = is_flexible(profile, persona_id)
    card = adapt_profile(profile, goi_b) if (flexible and goi_b) else profile
    correction = ""
    if not goi_b:
        me = _single(card.get("xung_ho", "")) or "tôi"
        why = "A chưa gọi B bằng từ nào"
    elif flexible or _fits(card, goi_b):
        me = "mình" if goi_b == "bạn" else goi_b
        why = f"A gọi B là '{goi_b}'"
    else:
        me = _own_term(card, goi_b)
        why = f"A gọi B là '{goi_b}' nhưng B là {card.get('gioi') or '?'} {_age(card) or '?'} tuổi"
        # "bạn" is how mass messages address anyone: answer in one's own age, do not correct.
        correction = "" if goi_b == "bạn" else (
            f"A tưởng bạn là '{goi_b}' nhưng bạn là {card.get('gioi') or ''} {_age(card) or ''} tuổi. "
            "Lượt này đính chính nhẹ MỘT lần như người thật (ví dụ: 'tôi là đàn ông mà', 'cô năm nay mới hai mươi thôi'), rồi nói tiếp chuyện."
        )
    you, guessed = _address_for_a(me, a_self, a_name, card)
    out = {"toi_xung": me, "goi_A": you, "goi_B": goi_b, "A_xung": a_self, "ly_do": why, "khoa": bool(goi_b), "doan": guessed, "dinh_chinh": correction}
    card = {**card, "xung_ho": me, "goi_nguoi_la": you}
    return out, card


# Compound words that contain a kin word but do not address anyone.
_COMPOUNDS = re.compile(
    r"(?i)(?<![\wÀ-ỹ])(đàn\s+ông|đàn\s+bà|bà\s+con|ông\s+bà|bạn\s+bè|anh\s+em\s+họ|chị\s+em\s+phụ\s+nữ|con\s+(trai|gái)|"
    r"(con|nhà|bố|mẹ|vợ|chồng|của\s+tôi)\s+(ông|bà|bác|chú|cô|anh|chị|em|cháu|bạn))(?![\wÀ-ỹ])"
)
_CORRECTION = re.compile(
    r"(?i)(đàn\s+ông|đàn\s+bà|con\s+trai|con\s+gái|phụ\s+nữ|là\s+nam|là\s+nữ|đâu\s+phải|không\s+phải|chứ\s+có\s+phải|nhầm|"
    r"\d+\s*tuổi|tuổi\s+rồi|có\s+tuổi|lớn\s+tuổi|già\s+rồi|còn\s+trẻ|mới\s+(hai|ba|mười|\d+))"
)


def _no_marks(text: str) -> str:
    import unicodedata

    text = (text or "").replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn")


_CORRECTION_PLAIN = re.compile(_no_marks(_CORRECTION.pattern))


def corrected(reply: str) -> bool:
    """Did B tell A it got B's gender or age wrong? Also when typed without diacritics."""
    return bool(_CORRECTION.search(reply or "") or _CORRECTION_PLAIN.search(_no_marks(reply or "")))


def check(reply: str, plan_: dict) -> list[str]:
    """Address words the reply must not use under this plan, and a missing correction."""
    me, you = plan_.get("toi_xung", ""), plan_.get("goi_A", "")
    if not me:
        return []
    body = _COMPOUNDS.sub(" ", reply or "")
    issues = []
    allowed = {me, you} - {""}
    if plan_.get("dinh_chinh"):
        # Correcting A has to quote A's word ("tôi đâu phải chị"), so it is allowed this turn.
        allowed |= {plan_.get("goi_B", ""), "tôi"} - {""}
        if not corrected(reply):
            issues.append("chua_dinh_chinh")
    for term in KIN:
        if term in allowed:
            continue
        if re.search(rf"(?i){_W}{term}{_E}(?!\s+{_NOT_ADDRESS}{_E})", body):
            issues.append(f"xung_ho_sai:{term}")
            break
    if me not in ("tôi", "mình") and "tôi" not in allowed and re.search(rf"(?i){_W}tôi{_E}", body):
        issues.append("xung_ho_tron:tôi")
    if me in KIN and me != you and not plan_.get("dinh_chinh") and _reversed(body, me):
        issues.append(f"xung_ho_dao:{me}")
    return issues


_PREP = r"(cho|với|giúp|giùm|hộ|của|để|là|nghe|bảo|nói|thì|gọi|nhắn|hỏi|chờ|đợi|cùng|như|mà)"


def _reversed(body: str, me: str) -> bool:
    """B's own word used to address A: "Em hiểu rồi chị…", "chị ơi", "chào chị" when B is chị."""
    for sentence in re.split(r"(?<=[.!?…\n])\s+", body):
        text = sentence.strip()
        if re.search(rf"(?i){_W}{me}\s+ơi{_E}", text) or re.search(rf"(?i){_W}(chào|thưa|dạ|cảm\s+ơn|cám\s+ơn)\s+{me}{_E}", text):
            return True
        tail = re.search(rf"(?i)([\wÀ-ỹ]+)\s*,?\s+{me}\s*[.!?…]*$", text)
        if tail and not re.fullmatch(rf"(?i){_PREP}", tail.group(1)):
            return True
    return False


def correction_line(plan_: dict, profile: dict) -> str:
    """Fallback that still corrects A, when the model failed twice."""
    me, you, wrong = plan_.get("toi_xung") or "tôi", plan_.get("goi_A") or "", plan_.get("goi_B") or ""
    gender, age = (profile.get("gioi") or "").lower(), _age(profile)
    who = {"nam": "đàn ông", "nữ": "phụ nữ"}.get(gender, "")
    fact = f"{me} là {who} mà" if who and _ROLE.get(wrong, ("", 0))[0] not in ("", gender) else f"{me} năm nay {age} tuổi rồi" if age else f"{me} đâu phải {wrong}"
    lead = f"Ơ {you} ơi, " if you else "Ơ, "
    tail = f", đâu phải {wrong}" if wrong and "đâu phải" not in fact else ""
    ask = f" {you.capitalize()} nói lại {me} nghe, giờ phải làm gì?" if you else " Giờ phải làm gì?"
    return f"{lead}{fact}{tail}.{ask}"


def feedback_note(plan_: dict) -> str:
    you = f"gọi A là '{plan_['goi_A']}'" if plan_.get("goi_A") else "CHƯA gọi A bằng từ xưng hô nào (viết câu không cần gọi A)"
    note = f"Xưng hô bắt buộc: tự xưng '{plan_['toi_xung']}', {you}. Không dùng từ xưng hô nào khác, không gọi A bằng từ A dùng để gọi bạn."
    if plan_.get("dinh_chinh"):
        note += " BẮT BUỘC đính chính trong câu này: " + plan_["dinh_chinh"]
    return note
