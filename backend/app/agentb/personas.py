"""Victim profile cards (docs/ke-hoach-agent-B.md, mục 5).

A card is plain JSON. The eight hand-written personas are converted from
`app.data.personas`, plus one generic default that fits most scams. A card can
also be generated from a short description.
"""

from __future__ import annotations

import logging
import random
import re

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.models import AgentPersona

log = logging.getLogger(__name__)

DEFAULT_ID = "mac-dinh"

_TECH = {"ba-nam": "thấp", "ong-sau": "thấp", "lan-nt": "vừa", "minh-sv": "cao", "huong-shop": "vừa", "tuan-vp": "cao", "khoa-tx": "vừa", "thu-me-bim": "vừa"}
_GENDER = {"ba-nam": "nữ", "ong-sau": "nam", "lan-nt": "nữ", "minh-sv": "nam", "huong-shop": "nữ", "tuan-vp": "nam", "khoa-tx": "nam", "thu-me-bim": "nữ"}
_REGION = {"bac": "miền Bắc", "trung": "miền Trung", "nam": "miền Nam"}

DEFAULT_PROFILE: dict = {
    "ten": "Hạnh",
    "xung_ho": "chị",
    "goi_nguoi_la": "em",
    "tuoi": 48,
    "gioi": "nữ",
    "nghe": "bán tạp hóa nhỏ ở đầu ngõ",
    "vung": "miền Bắc",
    "ranh_cong_nghe": "vừa",
    "tinh_cach": "hợp tác, dễ lo, hơi cả tin nhưng cẩn thận chuyện tiền, hay hỏi lại cho chắc",
    "hoan_canh": "chồng đi làm xa, hai con đang đi học, có ít tiền tiết kiệm trong tài khoản",
    "cach_nhan": "câu ngắn, có dấu nhưng hay gõ vội, thỉnh thoảng dùng 'ạ', 'nhé', '...'",
    "linh_hoat": True,
    "thong_tin_gia": {
        "ho_ten": "Phạm Thị Hạnh",
        "sdt": "0936000555",
        "ngan_hang": "Agribank",
        "so_tk": "1508205000555",
        "cccd": "001178000555",
        "dia_chi": "ngõ 5 Tân Mai, Hoàng Mai, Hà Nội",
    },
}


def convert_legacy(row: dict, pronouns: dict) -> dict:
    fake = row.get("fake_profile") or {}
    selfs = (pronouns or {}).get("self") or ["tôi"]
    others = (pronouns or {}).get("other") or ["bạn"]
    return {
        "ten": row["display_name"].split()[-1],
        "xung_ho": selfs[0],
        "goi_nguoi_la": others[0],
        "tuoi": row["age"],
        "gioi": _GENDER.get(row["id"], ""),
        "nghe": row["job"],
        "vung": _REGION.get(row.get("region", ""), ""),
        "ranh_cong_nghe": _TECH.get(row["id"], "vừa"),
        "tinh_cach": row.get("texting_style", ""),
        "hoan_canh": row.get("bio", ""),
        "cach_nhan": row.get("texting_style", ""),
        "thong_tin_gia": {
            "ho_ten": fake.get("full_name", row["display_name"]),
            "sdt": fake.get("phone", ""),
            "ngan_hang": fake.get("bank_name", ""),
            "so_tk": fake.get("bank_account", ""),
            "cccd": fake.get("cccd", ""),
            "dia_chi": fake.get("address", ""),
        },
        "vi_du": row.get("examples", []),
    }


def seed_personas(session) -> None:
    from app.data.personas import PERSONAS, PRONOUNS

    have = set(session.scalars(select(AgentPersona.id)).all())
    if DEFAULT_ID not in have:
        session.add(AgentPersona(id=DEFAULT_ID, name="Vai mặc định: chị Hạnh, 48 tuổi", profile=DEFAULT_PROFILE, is_default=True))
    for row in PERSONAS:
        if row["id"] in have:
            continue
        session.add(
            AgentPersona(
                id=row["id"],
                name=f"{row['label']}: {row['display_name']}, {row['age']} tuổi",
                profile=convert_legacy(row, PRONOUNS.get(row["id"], {})),
                is_default=False,
            )
        )


def fake_numbers(profile: dict) -> set[str]:
    """Digit runs B may say: only the fake ones on its own card."""
    found = set()
    for value in (profile.get("thong_tin_gia") or {}).values():
        digits = re.sub(r"\D", "", str(value))
        if len(digits) >= 3:
            found.add(digits)
    return found


# --- Card from a short description -----------------------------------------------


class FakeInfo(BaseModel):
    ho_ten: str = ""
    sdt: str = ""
    ngan_hang: str = ""
    so_tk: str = ""
    cccd: str = ""
    dia_chi: str = ""


class ProfileOut(BaseModel):
    ten: str
    xung_ho: str
    goi_nguoi_la: str
    tuoi: int
    gioi: str = ""
    nghe: str = ""
    vung: str = ""
    ranh_cong_nghe: str = "vừa"
    tinh_cach: str = ""
    hoan_canh: str = ""
    cach_nhan: str = ""
    thong_tin_gia: FakeInfo = Field(default_factory=FakeInfo)


PROFILE_SYSTEM = """Bạn tạo hồ sơ một người Việt Nam bình thường để đóng vai nạn nhân trong hệ thống chống lừa đảo.
Từ mô tả ngắn, điền đủ các trường, cụ thể và nhất quán: tên gọi, cách tự xưng và cách gọi người lạ hợp tuổi và vùng miền, nghề, hoàn cảnh, tính cách, cách nhắn tin.
thong_tin_gia là thông tin GIẢ, không thuộc về ai: số điện thoại 10 số bắt đầu 09 hoặc 03, số tài khoản 10 đến 14 số, căn cước 12 số.
Không viết gì ngoài JSON."""


def _random_fake() -> dict:
    rng = random.Random()
    return {
        "sdt": "09" + "".join(str(rng.randint(0, 9)) for _ in range(8)),
        "so_tk": "".join(str(rng.randint(0, 9)) for _ in range(12)),
        "cccd": "0" + "".join(str(rng.randint(0, 9)) for _ in range(11)),
    }


def generate_profile(description: str, provider) -> dict:
    """Build a card from a few words. Falls back to the default card with a new name on failure."""
    description = (description or "").strip()[:300]
    if not description:
        return dict(DEFAULT_PROFILE)
    if getattr(provider, "is_mock", False):
        card = dict(DEFAULT_PROFILE)
        card["nghe"] = description
        return card
    from app.agent.textutil import pack

    try:
        out = provider.complete(ProfileOut, PROFILE_SYSTEM, pack("Tạo hồ sơ theo mô tả.", {"mo_ta": description}), 0.8, role="planner", max_tokens=600, timeout=20)
        card = out.model_dump()
    except Exception:
        log.warning("Không tạo được thẻ vai từ mô tả, dùng thẻ mặc định.", exc_info=True)
        card = dict(DEFAULT_PROFILE)
        card["nghe"] = description
        return card
    fake = card.get("thong_tin_gia") or {}
    for key, value in _random_fake().items():
        digits = re.sub(r"\D", "", str(fake.get(key, "")))
        if len(digits) < 9:
            fake[key] = value
    card["thong_tin_gia"] = fake
    return normalize_card(card)


def normalize_card(card: dict) -> dict:
    """One plain word each for xung_ho and goi_nguoi_la ('Anh/chị' -> 'anh'), lowercase gender."""
    from app.agentb.address import _single

    card = dict(card)
    card["gioi"] = (card.get("gioi") or "").strip().lower()
    card["xung_ho"] = _single(card.get("xung_ho", "")) or "tôi"
    card["goi_nguoi_la"] = _single(card.get("goi_nguoi_la", "")) or "bạn"
    return card
