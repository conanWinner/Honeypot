"""Create chats, take in A's messages, and describe a chat for the API."""

from __future__ import annotations

import random
import uuid

from sqlalchemy import select

from app.agentb import intel as intel_mod
from app.agentb import risk
from app.agentb.personas import DEFAULT_ID, OWNER_ID, generate_profile
from app.models import AgentPersona, Chat, ChatMessage, Script


def _id() -> str:
    return uuid.uuid4().hex


def create_chat(
    session,
    provider=None,
    persona_id: str = "",
    persona_desc: str = "",
    channel: str = "web",
    external_chat_id: str = "",
    demo_card_id: str = "",
    data_use: str = "",
    profile: dict | None = None,
) -> Chat:
    if profile:
        profile = dict(profile)
        persona_id = OWNER_ID
    elif persona_desc.strip():
        profile = generate_profile(persona_desc, provider)
        persona_id = "tu-mo-ta"
    else:
        persona = session.get(AgentPersona, persona_id or DEFAULT_ID)
        if persona is None:
            persona = session.get(AgentPersona, DEFAULT_ID)
        if persona is None:
            raise ValueError("Chưa có thẻ vai nào. Khởi động lại API để nạp thẻ mặc định.")
        profile = dict(persona.profile)
        persona_id = persona.id
    if not data_use:
        # Web and demo chats are test data. Telegram chats stay private until the user opts in.
        data_use = "private" if channel == "telegram" else "contribute"
    chat = Chat(
        id=_id(),
        channel=channel,
        external_chat_id=external_chat_id,
        persona_id=persona_id,
        persona_snapshot=profile,
        status="active",
        risk_level=0,
        risk_labels=[],
        risk_history=[],
        data_use=data_use,
        memory={"ma_gia": "".join(str(random.randint(0, 9)) for _ in range(6))},
        demo_card_id=demo_card_id,
        turn=0,
    )
    session.add(chat)
    session.flush()
    return chat


def receive(session, chat: Chat, text: str, external_message_id: str = "") -> ChatMessage | None:
    """Store one A message right away and harvest what it gives away. Duplicate external ids are ignored."""
    text = (text or "").strip()
    if not text:
        return None
    if external_message_id:
        seen = session.scalar(
            select(ChatMessage.id).where(ChatMessage.chat_id == chat.id, ChatMessage.external_message_id == external_message_id)
        )
        if seen:
            return None
    message = ChatMessage(id=_id(), chat_id=chat.id, role="A", content=text[:4000], turn=0, external_message_id=external_message_id)
    session.add(message)
    session.flush()
    intel_mod.harvest(session, chat.id, message)
    return message


def describe(session, chat: Chat, busy: bool = False) -> dict:
    messages = session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat.id).order_by(ChatMessage.created_at)).all()
    last_trace = next((m.trace for m in reversed(messages) if m.role == "B" and m.trace), None) or {}
    draft = None
    if chat.draft_script_id:
        script = session.get(Script, chat.draft_script_id)
        if script is not None:
            draft = {
                "id": script.id,
                "title": script.title,
                "category": script.category,
                "description": script.description,
                "script": script.script,
                "parent_id": script.parent_id,
                "approved": script.approved,
                "review_note": script.review_note,
            }
    memory = dict(chat.memory or {})
    memory.pop("ma_gia", None)
    return {
        "id": chat.id,
        "channel": chat.channel,
        "status": chat.status,
        "persona_id": chat.persona_id,
        "persona": chat.persona_snapshot,
        "data_use": chat.data_use,
        "demo_card_id": chat.demo_card_id,
        "turn": chat.turn,
        "busy": busy,
        "waiting": sum(1 for m in messages if m.role == "A" and m.turn == 0),
        "messages": [
            {"id": m.id, "role": m.role, "content": m.content, "turn": m.turn, "created_at": m.created_at.isoformat() if m.created_at else None, "latency_ms": m.latency_ms or None}
            for m in messages
        ],
        "risk": {
            "level": chat.risk_level,
            "name": risk.LEVEL_NAMES.get(chat.risk_level, ""),
            "labels": risk.explain(chat.risk_labels or []),
            "history": chat.risk_history or [],
        },
        "intel": intel_mod.summary(session, chat.id),
        "missing": intel_mod.missing_targets(intel_mod.summary(session, chat.id)),
        "prediction": memory.get("du_doan") or {},
        "last_trace": last_trace,
        "memory": memory,
        "matched_script_id": chat.matched_script_id,
        "collect": chat.collect_result or {},
        "draft_script": draft,
    }
