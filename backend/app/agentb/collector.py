"""Collect new scam scripts from B's chats (docs/ke-hoach-agent-B.md, mục 10).

Runs in the background after a sent turn, or when A has gone quiet. Only chats
with data_use = "contribute" are used. Two steps: nearest scripts by search,
then a model decides old / variant / new. Old writes nothing to the library.
New and variant become a pending row (approved = 0) holding A's masked lines.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.agent.orchestrator import pack
from app.agentb import intel as intel_mod
from app.agentb.prompts import COLLECT_SYSTEM, MASK_SYSTEM
from app.agentb.schemas import CollectOut, MaskCheck
from app.llm.base import LLMError
from app.models import Chat, ChatMessage, Script
from app.taxonomy import CATEGORIES

log = logging.getLogger(__name__)

_PLACEHOLDER = {
    "bank_account": "[SỐ_TÀI_KHOẢN]",
    "phone": "[SỐ_ĐIỆN_THOẠI]",
    "zalo": "[ZALO]",
    "telegram": "[TELEGRAM]",
    "link": "[LINK]",
    "wallet": "[VÍ]",
    "name": "[TÊN_NGƯỜI]",
    "app": None,
    "org": None,
    "amount": None,
}
_LEFTOVER = (
    (re.compile(r"https?://\S+|www\.\S+|\b[\w-]+\.(?:com|vn|net|top|xyz|vip|cc|io|info|online|site|shop|link)(?:/\S*)?\b", re.I), "[LINK]"),
    (re.compile(r"@[A-Za-z0-9_]{4,}"), "[TELEGRAM]"),
    (re.compile(r"(?<!\d)(?:\d[\s.\-]?){9,19}\d(?!\d)"), "[SỐ]"),
    (re.compile(r"\b0x[a-fA-F0-9]{20,}\b|\bT[1-9A-HJ-NP-Za-km-z]{25,40}\b"), "[VÍ]"),
)


def _digits_pattern(value: str) -> re.Pattern[str]:
    return re.compile(r"[\s.\-]?".join(re.escape(ch) for ch in value))


def mask(lines: list[str], rows: list[dict]) -> str:
    text = "\n".join(lines)
    holders = [str((row.get("extra") or {}).get("chu_tk") or "") for row in rows]
    for row in sorted(rows, key=lambda r: -len(r["value"])):
        placeholder = _PLACEHOLDER.get(row["kind"])
        if not placeholder:
            continue
        value = row["value"]
        if value.isdigit() and len(value) >= 6:
            text = _digits_pattern(value).sub(placeholder, text)
        else:
            text = re.sub(re.escape(value), placeholder, text, flags=re.I)
    for name in holders:
        if name and len(name) >= 4:
            text = re.sub(re.escape(name), "[TÊN_NGƯỜI]", text, flags=re.I)
    for pattern, placeholder in _LEFTOVER:
        text = pattern.sub(placeholder, text)
    return text


def _model_mask_pass(provider, text: str) -> str:
    if getattr(provider, "is_mock", False):
        return text
    try:
        out = provider.complete(MaskCheck, MASK_SYSTEM, pack("Liệt kê chuỗi còn sót.", {"van_ban": text[:4000]}), 0.0, role="guard", max_tokens=300, timeout=15)
    except LLMError:
        return text
    for item in out.con_sot[:20]:
        item = (item or "").strip()
        if len(item) >= 3 and "[" not in item:
            text = text.replace(item, "[ĐÃ_CHE]")
    return text


def _candidates(session, text: str, provider, exclude: set[str]) -> list[dict]:
    from app.services.matching import search_scripts

    found: dict[str, dict] = {}
    for status in ("published", "pending"):
        try:
            ranked = search_scripts(session, text, provider, k=5, status=status)
        except Exception:
            log.warning("Không tìm được ứng viên kịch bản.", exc_info=True)
            ranked = []
        for item in ranked:
            script = item["script"]
            if script.id in exclude:
                continue
            if script.id not in found or item["score"] > found[script.id]["score"]:
                found[script.id] = {"script": script, "score": item["score"]}
    ranked = sorted(found.values(), key=lambda item: -item["score"])[:5]
    return [
        {
            "id": item["script"].id,
            "title": item["script"].title,
            "da_duyet": item["script"].status == "published",
            "parent_id": item["script"].parent_id,
            "mo_ta": (item["script"].description or item["script"].summary or "")[:500],
            "mau": (item["script"].script or " / ".join(p for s in (item["script"].steps or []) for p in (s.get("phrases") or [])[:2]))[:500],
            "diem": item["score"],
        }
        for item in ranked
    ]


def _mock_decide(candidates: list[dict]) -> CollectOut:
    top = candidates[0] if candidates else None
    if top and top["diem"] >= 0.5:
        return CollectOut(relation="cu", target_id=top["id"], reason=f"Giống «{top['title']}» (điểm {top['diem']:.2f}).")
    return CollectOut(relation="moi", target_id=top["id"] if top else "", reason="Không khớp chắc kịch bản nào.", title="Kịch bản mới từ hội thoại", category="other", description="Kịch bản chưa có trong thư viện, cần người duyệt xem lại.")


def should_collect(chat: Chat, idle: bool = False) -> tuple[bool, str]:
    if chat.data_use != "contribute":
        return False, "Hội thoại chưa được phép đóng góp."
    if chat.risk_level < 2:
        return False, "Mức nguy cơ dưới 2."
    if (chat.collect_result or {}).get("turn") == chat.turn and not idle:
        return False, "Đã thu thập ở lượt này."
    prediction = (chat.memory or {}).get("du_doan") or {}
    if idle:
        return True, "A im lặng quá lâu."
    if not prediction.get("khop_kich_ban"):
        return True, "Dự đoán không khớp kịch bản nào."
    if float(prediction.get("do_tin") or 0) < 0.5:
        return True, "Dự đoán chưa chắc."
    if chat.turn and chat.turn % 4 == 0:
        return True, "Định kỳ 4 lượt."
    return False, "Dự đoán đang khớp kịch bản đã biết."


def collect(session, chat: Chat, provider, reason: str = "") -> dict:
    lines = list(session.scalars(select(ChatMessage.content).where(ChatMessage.chat_id == chat.id, ChatMessage.role == "A").order_by(ChatMessage.created_at)).all())
    if not lines:
        return {"relation": None, "reason": "Chưa có lời nào của A."}
    a_text = "\n".join(lines)
    exclude = {chat.draft_script_id} if chat.draft_script_id else set()
    candidates = _candidates(session, a_text[-3000:], provider, exclude)
    if getattr(provider, "is_mock", False):
        out = _mock_decide(candidates)
    else:
        context = {"loi_cua_A": lines[-40:], "ung_vien": candidates, "danh_sach_nhom": list(CATEGORIES.keys())}
        try:
            out = provider.complete(CollectOut, COLLECT_SYSTEM, pack("Phân loại hội thoại này.", context), 0.1, role="extract", max_tokens=700, timeout=30)
        except LLMError as exc:
            return {"relation": None, "reason": f"Gọi model lỗi: {type(exc).__name__}"}
    ids = {c["id"] for c in candidates}
    if out.relation in ("cu", "bien_the") and out.target_id not in ids:
        # The model named something that is not a candidate: treat as new rather than trust it.
        out.relation, out.target_id = "moi", ""
    result = {
        "turn": chat.turn,
        "relation": out.relation,
        "target_id": out.target_id,
        "reason": out.reason,
        "trigger": reason,
        "candidates": [{"id": c["id"], "title": c["title"], "diem": c["diem"], "da_duyet": c["da_duyet"]} for c in candidates],
        "at": datetime.now(timezone.utc).isoformat(),
    }
    if out.relation == "cu":
        chat.matched_script_id = out.target_id
        chat.collect_result = result
        return result
    rows = intel_mod.summary(session, chat.id)
    masked = _model_mask_pass(provider, mask(lines, rows))
    category = out.category if out.category in CATEGORIES else "other"
    target = session.get(Script, out.target_id) if out.target_id else None
    parent_id = None
    if out.relation == "bien_the" and target is not None:
        parent_id = target.parent_id or target.id if target.status == "published" else target.parent_id
    now = datetime.now(timezone.utc)
    script = session.get(Script, chat.draft_script_id) if chat.draft_script_id else None
    if script is None:
        script = Script(
            id=f"hs-{uuid.uuid4().hex[:10]}",
            parent_id=parent_id,
            title=(out.title or "Kịch bản mới từ hội thoại")[:200],
            category=category,
            channel=chat.channel[:24],
            brand="",
            summary=(out.description or "")[:2000],
            steps=[],
            hooks=[],
            red_flags=[],
            advice="",
            indicators={},
            sources=[{"type": "conversation", "ref": chat.id}],
            first_seen=now,
            last_seen=now,
            occurrence_count=1,
            status="pending",
            relation="variant" if parent_id else "new_root",
            approved=0,
            conversation_id=chat.id,
        )
        session.add(script)
        chat.draft_script_id = script.id
    elif script.approved != 0:
        # Already reviewed: leave it, record the new verdict only.
        result["script_id"] = script.id
        chat.collect_result = result
        return result
    script.parent_id = parent_id
    script.relation = "variant" if parent_id else "new_root"
    script.title = (out.title or script.title)[:200]
    script.category = category
    script.description = out.description or script.description
    script.summary = (out.description or script.summary)[:2000]
    script.script = masked[:6000]
    script.review_note = out.reason[:1000]
    script.last_seen = now
    script.embedding = None
    session.flush()
    try:
        from app.services.library import embed_script

        embed_script(session, script.id, provider)
    except Exception:
        log.warning("Không gắn được embedding cho kịch bản chờ duyệt.", exc_info=True)
    result["script_id"] = script.id
    chat.collect_result = result
    return result


def maybe_collect(factory, provider, chat_id: str, idle: bool = False, force: bool = False) -> dict | None:
    with factory() as session:
        chat = session.get(Chat, chat_id)
        if chat is None:
            return None
        if not force:
            ok, why = should_collect(chat, idle)
            if not ok:
                return None
        else:
            if chat.data_use != "contribute":
                return {"relation": None, "reason": "Hội thoại chưa được phép đóng góp."}
            why = "Yêu cầu thủ công."
        result = collect(session, chat, provider, why)
        session.commit()
        return result


def approve(session, script_id: str, provider=None) -> Script | None:
    script = session.get(Script, script_id)
    if script is None:
        return None
    script.approved = 1
    script.status = "published"
    script.updated_at = datetime.now(timezone.utc)
    session.flush()
    if provider is not None:
        from app.services.library import embed_script

        script.embedding = None
        embed_script(session, script.id, provider)
    return script


def reject(session, script_id: str) -> Script | None:
    script = session.get(Script, script_id)
    if script is None:
        return None
    script.approved = -1
    script.status = "rejected"
    return script
