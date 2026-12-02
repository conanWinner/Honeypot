"""How B types, by age (and region when known), decided in code like xưng hô.

A grandmother and a student do not write the same message. The sample personas
already carry a hand-made style (app.data.personas.STYLES); the generic agent and
a user who only gave gender and age get one from their age band. The style is used
twice: hints and two or three example lines in the model's context, then small
deterministic edits on the final reply (app.agent.humanize: dropped diacritics for
some older people, ko/đc/r for younger ones, no capitals for teenagers). Digits
and meaning are never touched.
"""

from __future__ import annotations

from app.data.personas import STYLES

_BANDS: dict[str, dict] = {
    # 60+: spelled out, slow, "...", "??", no tech words. A third of chats without diacritics.
    "gia": {
        "case": "normal", "max_chars": 120, "abbrev": {}, "ellipsis": True, "strip_marks": 0.3, "elder": True, "ms_per_char": 100,
        "habits": "Người lớn tuổi gõ điện thoại chậm: câu ngắn, viết đủ chữ, không viết tắt, không emoji, hay dùng '...' và '??'. "
                  "Không biết từ công nghệ, gọi là 'cái ứng dụng', 'cái đường link'. Hay nói phải hỏi con cháu.",
        "vi_du": ["{Me} không rành cái ứng dụng này lắm...", "Thế à, để {me} hỏi con đã", "Cái chỗ ấy {me} nhìn mãi không thấy??"],
    },
    # 40-59: full sentences with marks, "nhé", "ạ", worries about money and children.
    "trung": {
        "case": "normal", "max_chars": 140, "abbrev_rate": 0.15, "abbrev": {"không": "ko"}, "ellipsis": True, "strip_marks": 0.05, "ms_per_char": 55,
        "habits": "Người trung niên: câu đủ ý, có dấu, hay dùng 'nhé', 'ạ', thỉnh thoảng '...'. Cẩn thận chuyện tiền, hay nhắc việc nhà, con cái.",
        "vi_du": ["Nghe phạt {me} cũng lo, mà phải hỏi lại cho chắc nhé", "Để {me} xem lại đã, đang dở tay tí"],
    },
    # 25-39: short, a few abbreviations, fewer "ạ".
    "tre": {
        "case": "normal", "max_chars": 100, "drop_final_period": True, "abbrev_rate": 0.6, "strip_marks": 0.05, "ms_per_char": 40,
        "abbrev": {"không": "ko", "được": "đc", "rồi": "r", "biết": "bt", "chuyển khoản": "ck", "tài khoản": "tk"},
        "habits": "Người trẻ đi làm: nhắn gọn, hay viết tắt (ko, đc, r, ck, tk), hay dùng 'ủa', 'hả', 'nha', 'á', ít 'ạ', không dùng '...', không văn vẻ, không than thở dài.",
        "vi_du": ["{Me} đang làm, tí {me} xem nha", "Phí gì mà nhiều vậy, {me} ko hiểu lắm"],
    },
    # under 25: lowercase, abbreviations, "á", "nha", ":))".
    "teen": {
        "case": "lower", "max_chars": 90, "drop_final_period": True, "abbrev_rate": 0.6, "strip_marks": 0.1, "ms_per_char": 35,
        "abbrev": {"không": "ko", "được": "đc", "rồi": "r", "gì": "j", "vậy": "z", "biết": "bt", "trước": "trc", "chuyển khoản": "ck", "tài khoản": "tk"},
        "emoticons": [":))", "huhu", "@@"],
        "habits": "Người rất trẻ: viết thường, tin rất ngắn, viết tắt (ko, đc, r, j, z), hay 'á', 'nha', 'ủa', 'hả', thỉnh thoảng ':))'.",
        "vi_du": ["ủa {me} có đăng ký j đâu", "ơ z là sao, {me} ko hiểu lắm"],
    },
}

_REGION = {
    "nam": ("Giọng miền Nam: 'vậy', 'nha', 'nè', 'dạ', 'hông'.", ["nha", "nè"]),
    "trung": ("Giọng miền Trung nhẹ: thỉnh thoảng 'rứa', 'mô', 'răng', không đặc giọng từng câu.", ["rứa", "hỉ"]),
    "bac": ("Giọng miền Bắc: 'thế', 'nhé', 'ạ', 'đấy'.", ["nhé", "đấy"]),
}


def band(age) -> str:
    try:
        age = int(age or 0)
    except (TypeError, ValueError):
        age = 0
    if not age:
        return "trung"
    return "gia" if age >= 60 else "trung" if age >= 40 else "tre" if age >= 25 else "teen"


def _region(profile: dict) -> str:
    text = (profile.get("vung") or "").lower()
    if "nam" in text or "tây" in text or "sài gòn" in text:
        return "nam"
    if "trung" in text or "nghệ" in text or "huế" in text:
        return "trung"
    if "bắc" in text or "hà nội" in text:
        return "bac"
    return ""


def style_for(profile: dict, persona_id: str = "") -> dict:
    """Style dict in the shape app.agent.humanize expects, plus habits and example lines."""
    if persona_id in STYLES:
        return dict(STYLES[persona_id])
    style = dict(_BANDS[band(profile.get("tuoi"))])
    region = _region(profile)
    if region:
        note, particles = _REGION[region]
        style["habits"] = style["habits"] + " " + note
        style["particles"] = particles
    return style


def hints(style: dict, me: str) -> dict:
    """What goes into the model's context: habits, a length cap and filled-in examples."""
    me = me or "tôi"
    lines = [line.replace("{Me}", me.capitalize()).replace("{me}", me) for line in style.get("vi_du", [])]
    return {"thoi_quen": style.get("habits", ""), "toi_da_ky_tu": int(style.get("max_chars", 140)), **({"vi_du": lines} if lines else {})}
