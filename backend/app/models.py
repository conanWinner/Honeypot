"""Tables for agent B (docs/ke-hoach-agent-B.md, mục 3)."""

from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Script(Base):
    """A scam script. On Postgres there is also a pgvector column embedding_vec (added in init_database)."""

    __tablename__ = "scripts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("scripts.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(32), index=True, default="other")
    # A's sample lines, masked when they come from a chat.
    script: Mapped[str] = mapped_column(Text, default="")
    # Short description, signs, advice.
    description: Mapped[str] = mapped_column(Text, default="")
    # 0 waiting for review, 1 approved, -1 rejected.
    approved: Mapped[int] = mapped_column(Integer, default=1, index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TelegramInbox(Base):
    __tablename__ = "telegram_inboxes"

    chat_id: Mapped[str] = mapped_column(String(24), primary_key=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    b_chat_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # /donggop: the user allows their chats to become library drafts.
    contribute: Mapped[bool] = mapped_column(Boolean, default=False)
    # Who B plays when it answers for this user (gender, age, short description), from /vai.
    owner_profile: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Answers so far while /vai is asking its questions: {"buoc": "gioi" | "tuoi" | "mo_ta", ...}.
    owner_setup: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class TelegramBusinessChat(Base):
    __tablename__ = "telegram_business_chats"

    connection_id: Mapped[str] = mapped_column(String(256), primary_key=True)
    peer_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    owner_id: Mapped[int] = mapped_column(BigInteger)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    last_update: Mapped[int] = mapped_column(BigInteger)
    b_chat_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class TelegramBusinessReceipt(Base):
    __tablename__ = "telegram_business_receipts"

    connection_id: Mapped[str] = mapped_column(String(256), primary_key=True)
    peer_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    message_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)


class TelegramDelivery(Base):
    __tablename__ = "telegram_deliveries"

    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(24))
    reply: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16), default="notice")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)


class AgentPersona(Base):
    """A victim profile card. The whole card is JSON so a new trait needs no migration."""

    __tablename__ = "agent_personas"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    profile: Mapped[dict] = mapped_column(JSON)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Chat(Base):
    """One conversation between a scammer (A) and agent B."""

    __tablename__ = "chats"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    channel: Mapped[str] = mapped_column(String(24), default="web", index=True)
    external_chat_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    persona_id: Mapped[str] = mapped_column(String(40))
    persona_snapshot: Mapped[dict] = mapped_column(JSON)
    # active | ended | handed_back
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    risk_level: Mapped[int] = mapped_column(Integer, default=0)
    risk_labels: Mapped[list] = mapped_column(JSON, default=list)
    risk_history: Mapped[list] = mapped_column(JSON, default=list)
    # private: only to answer inside this chat. contribute: may become a library draft.
    data_use: Mapped[str] = mapped_column(String(16), default="private")
    memory: Mapped[dict] = mapped_column(JSON, default=dict)
    matched_script_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    draft_script_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    collect_result: Mapped[dict] = mapped_column(JSON, default=dict)
    demo_card_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    turn: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    chat_id: Mapped[str] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), index=True)
    # "A" (scammer) or "B" (agent). Only sent replies are stored as B.
    role: Mapped[str] = mapped_column(String(2))
    content: Mapped[str] = mapped_column(Text)
    # A messages start at 0 (not answered yet) and take the turn number B answered them in.
    turn: Mapped[int] = mapped_column(Integer, default=0, index=True)
    external_message_id: Mapped[str] = mapped_column(String(128), default="")
    trace: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Intel(Base):
    """A fact the scammer gave away. Every row points at the A message it came from."""

    __tablename__ = "intel"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    chat_id: Mapped[str] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(24), index=True)
    value: Mapped[str] = mapped_column(String(300), index=True)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)
    # A repeated it or agreed after B read it back. It says B wrote it down right,
    # not that it belongs to a scammer.
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IntelVerdict(Base):
    """An operator's decision on a value. Only this table counts as strong evidence."""

    __tablename__ = "intel_verdicts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24), index=True)
    value: Mapped[str] = mapped_column(String(300), index=True)
    # scam | legit
    verdict: Mapped[str] = mapped_column(String(8))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
