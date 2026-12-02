"""What A gave away. Every row points at the A message it came from (mục 3, bảng intel)."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select

from app.agent.casefile import harvest_indicators, holder_name
from app.agent.textutil import fold
from app.models import ChatMessage, Intel, IntelVerdict

KINDS = ("bank_account", "phone", "zalo", "telegram", "link", "app", "wallet", "name", "org", "amount")
NUMERIC = {"bank_account", "phone", "wallet"}

# harvest_indicators bucket -> intel kind
_BUCKETS = {
    "bank_accounts": "bank_account",
    "phones": "phone",
    "hotlines": "phone",
    "urls": "link",
    "apk": "app",
    "apps": "app",
    "remote_ids": "app",
    "telegram": "telegram",
    "zalo": "zalo",
    "crypto_wallets": "wallet",
    "ewallets": "wallet",
}

_CHAT_APPS = {"zalo", "telegram", "facebook", "messenger", "viber", "whatsapp", "sms", "tin nhan"}

_NEGATE = re.compile(
    r"(?i)(không\s+đúng|ko\s+đúng|k\s+đúng|khong\s+dung|chưa\s+đúng|sai\s+rồi|sai\s+số|nhầm|không\s+phải|chưa\s+phải|"
    r"kiểm\s+tra\s+lại|kiem\s+tra\s+lai|để\s+.{0,12}xem\s+lại|khoan)"
)
_AFFIRM = re.compile(r"(?i)\b(đúng|dung|chuẩn|chuan|ok|okay|oke|phải|phai|chính xác|chinh xac|vâng|vang|dạ đúng|uh|ừ)\b")


def _id() -> str:
    return uuid.uuid4().hex


def digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def normalize(kind: str, value: str) -> str:
    value = (value or "").strip().strip(".,;:!?\"'()[]")
    if kind in NUMERIC and len(digits(value)) >= 6 and not re.search(r"[a-zA-Z]{3,}", value):
        return digits(value)
    if kind in ("phone",):
        return digits(value)
    if kind == "link":
        value = re.sub(r"^https?://", "", value.lower()).rstrip("/")
        return value
    return re.sub(r"\s+", " ", value)[:300]


def appears_in(kind: str, value: str, source: str) -> bool:
    """True when the value is something A actually wrote."""
    if not value:
        return False
    if kind in NUMERIC or kind == "phone":
        want = digits(value)
        if len(want) >= 6:
            return want in digits_with_gaps(source)
    folded_value = re.sub(r"\s+", " ", fold(value)).strip()
    folded_source = re.sub(r"\s+", " ", fold(source))
    if kind == "link":
        folded_value = re.sub(r"^https?://", "", folded_value).rstrip("/")
    if kind == "amount":
        want = digits(value)
        if want and want in digits(source):
            return True
        # "350k", "350 nghìn"
        number = re.match(r"\d+", folded_value)
        return bool(number) and number.group(0) in folded_source
    return len(folded_value) >= 2 and folded_value in folded_source


def digits_with_gaps(text: str) -> str:
    """All digit runs in order, joined by a separator, so a number split by spaces or dots still matches."""
    runs = re.findall(r"\d[\d\s.\-]*\d|\d", text or "")
    return "|".join(re.sub(r"\D", "", run) for run in runs)


def _existing(session, chat_id: str) -> dict[tuple[str, str], Intel]:
    rows = session.scalars(select(Intel).where(Intel.chat_id == chat_id)).all()
    return {(row.kind, row.value): row for row in rows}


def _put(session, chat_id: str, message_id: str, kind: str, value: str, extra: dict | None, have: dict) -> Intel | None:
    value = normalize(kind, value)
    if not value or kind not in KINDS:
        return None
    key = (kind, value)
    if key in have:
        row = have[key]
        if extra:
            merged = dict(row.extra or {})
            for k, v in extra.items():
                if v and not merged.get(k):
                    merged[k] = v
            row.extra = merged
        return row
    row = Intel(id=_id(), chat_id=chat_id, message_id=message_id, kind=kind, value=value, extra=extra or {}, confirmed=False)
    session.add(row)
    have[key] = row
    return row


def harvest(session, chat_id: str, message: ChatMessage) -> list[Intel]:
    """Rule-based pass over one A message. Runs when the message arrives."""
    found = harvest_indicators(message.content)
    have = _existing(session, chat_id)
    added = []
    holder = ""
    # Run per sentence so the name does not run into the next sentence's first word.
    for sentence in re.split(r"(?<=[.!?\n])\s+", message.content):
        holder = holder or holder_name(sentence)
    for bucket, kind in _BUCKETS.items():
        for value in found.get(bucket) or []:
            if kind == "app" and fold(str(value)).strip() in _CHAT_APPS:
                continue
            extra = {}
            if kind == "bank_account" and holder:
                extra["chu_tk"] = holder
            row = _put(session, chat_id, message.id, kind, str(value), extra, have)
            if row is not None:
                added.append(row)
    # Sessions do not autoflush; a draft in the same session must see these rows.
    session.flush()
    return added


def accept_facts(session, chat_id: str, facts: list[dict], a_messages: list[ChatMessage]) -> tuple[list[Intel], list[dict]]:
    """Keep model-extracted facts only when the value is in what A wrote. Returns (rows, rejected)."""
    have = _existing(session, chat_id)
    kept: list[Intel] = []
    rejected: list[dict] = []
    for fact in facts:
        kind = (fact.get("kind") or "").strip()
        value = (fact.get("value") or "").strip()
        source = None
        for message in a_messages:
            if appears_in(kind, value, message.content):
                source = message
                break
        if kind == "app" and fold(value).strip() in _CHAT_APPS:
            rejected.append({"kind": kind, "value": value[:80], "ly_do": "kênh liên lạc, không phải app A bảo cài"})
            continue
        if kind not in KINDS or source is None:
            rejected.append({"kind": kind, "value": value[:80], "ly_do": "không có trong lời A"})
            continue
        extra = {}
        a_all = " ".join(m.content for m in a_messages)
        if fact.get("ngan_hang") and fold(str(fact["ngan_hang"])).strip() and fold(str(fact["ngan_hang"])).strip() in fold(a_all):
            extra["ngan_hang"] = fact["ngan_hang"][:60]
        elif fact.get("ngan_hang"):
            rejected.append({"kind": "ngan_hang", "value": str(fact["ngan_hang"])[:60], "ly_do": "A chưa nhắc tên ngân hàng này"})
        if fact.get("chu_tk") and appears_in("name", fact["chu_tk"], " ".join(m.content for m in a_messages)):
            extra["chu_tk"] = fact["chu_tk"][:80]
        row = _put(session, chat_id, source.id, kind, value, extra, have)
        if row is not None:
            kept.append(row)
    session.flush()
    return kept, rejected


def note_confirmations(session, chat_id: str, batch: list[ChatMessage], read_back: list[str]) -> list[str]:
    """A repeats a value in a later message, or agrees right after B read it back: mark confirmed."""
    confirmed = []
    batch_ids = {message.id for message in batch}
    batch_text = "\n".join(message.content for message in batch)
    gaps = digits_with_gaps(batch_text)
    # "Không đúng, để tôi kiểm tra lại" contains "đúng" but is not a yes.
    negates = bool(_NEGATE.search(batch_text))
    agrees = bool(_AFFIRM.search(batch_text)) and not negates
    rows = session.scalars(select(Intel).where(Intel.chat_id == chat_id, Intel.confirmed.is_(False))).all()
    for row in rows:
        if row.kind not in NUMERIC:
            continue
        repeated = row.message_id not in batch_ids and len(row.value) >= 6 and row.value in gaps and not negates
        if repeated or (agrees and row.value in read_back):
            row.confirmed = True
            confirmed.append(row.value)
    return confirmed


def summary(session, chat_id: str) -> list[dict]:
    rows = session.scalars(select(Intel).where(Intel.chat_id == chat_id).order_by(Intel.created_at)).all()
    return [{"kind": row.kind, "value": row.value, "extra": row.extra or {}, "confirmed": row.confirmed, "message_id": row.message_id} for row in rows]


def verified_scam_values(session, chat_id: str) -> list[str]:
    rows = session.scalars(select(Intel).where(Intel.chat_id == chat_id)).all()
    if not rows:
        return []
    verdicts = session.scalars(select(IntelVerdict).where(IntelVerdict.verdict == "scam")).all()
    known = {(v.kind, v.value) for v in verdicts}
    return [row.value for row in rows if (row.kind, row.value) in known]


def missing_targets(rows: list[dict]) -> list[str]:
    kinds = {row["kind"] for row in rows}
    gaps = []
    if not ({"name", "org"} & kinds):
        gaps.append("danh_tinh")
    if not ({"phone", "zalo", "telegram"} & kinds):
        gaps.append("lien_lac")
    accounts = [row for row in rows if row["kind"] == "bank_account"]
    if not accounts:
        gaps.append("tai_khoan")
    elif not any((row.get("extra") or {}).get("chu_tk") for row in accounts) and "name" not in kinds:
        gaps.append("chu_tai_khoan")
    if not ({"link", "app"} & kinds):
        gaps.append("link_app")
    if "amount" not in kinds:
        gaps.append("so_tien")
    gaps.append("buoc_tiep")
    return gaps
