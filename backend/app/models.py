"""Tables. Embeddings live in JSON everywhere and in a pgvector column on Postgres."""

from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Persona(Base):
    __tablename__ = "personas"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    label: Mapped[str] = mapped_column(String(80))
    display_name: Mapped[str] = mapped_column(String(80))
    age: Mapped[int] = mapped_column(Integer)
    job: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(80))
    region: Mapped[str] = mapped_column(String(16))
    texting_style: Mapped[str] = mapped_column(Text)
    bio: Mapped[str] = mapped_column(Text)
    hooks: Mapped[list] = mapped_column(JSON)
    hook_tokens: Mapped[list] = mapped_column(JSON)
    fake_profile: Mapped[dict] = mapped_column(JSON)
    examples: Mapped[list] = mapped_column(JSON)

    conversations: Mapped[list["Conversation"]] = relationship(back_populates="persona")


class Script(Base):
    __tablename__ = "scripts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("scripts.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(32), index=True)
    channel: Mapped[str] = mapped_column(String(24), index=True)
    brand: Mapped[str] = mapped_column(String(80), default="")
    summary: Mapped[str] = mapped_column(Text)
    steps: Mapped[list] = mapped_column(JSON)
    hooks: Mapped[list] = mapped_column(JSON)
    red_flags: Mapped[list] = mapped_column(JSON)
    advice: Mapped[str] = mapped_column(Text)
    indicators: Mapped[dict] = mapped_column(JSON, default=lambda: {})
    sources: Mapped[list] = mapped_column(JSON)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1)
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(16), index=True, default="published")
    novelty_note: Mapped[str] = mapped_column(Text, default="")
    # How extraction filed this row: new_root, variant or duplicate. A duplicate
    # waits in the queue with merge_target set; approving it merges into that script.
    relation: Mapped[str] = mapped_column(String(16), default="")
    merge_target: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    # Agent B fields (docs/ke-hoach-agent-B.md, mục 3).
    script: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    # 0 waiting for review, 1 approved, -1 rejected.
    approved: Mapped[int] = mapped_column(Integer, default=1, index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    review_note: Mapped[str] = mapped_column(Text, default="")

    parent: Mapped["Script | None"] = relationship(remote_side="Script.id")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    channel: Mapped[str] = mapped_column(String(24), index=True)
    persona_id: Mapped[str] = mapped_column(ForeignKey("personas.id"))
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    state: Mapped[dict] = mapped_column(JSON)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    provider: Mapped[str] = mapped_column(String(32), default="")
    extracted_script_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    persona: Mapped[Persona] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    reasoning: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class TelegramInbox(Base):
    __tablename__ = "telegram_inboxes"

    chat_id: Mapped[str] = mapped_column(String(24), primary_key=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id"), nullable=True)
    b_chat_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # /donggop: the user allows their chats to become library drafts.
    contribute: Mapped[bool] = mapped_column(Boolean, default=False)


class TelegramBusinessChat(Base):
    __tablename__ = "telegram_business_chats"

    connection_id: Mapped[str] = mapped_column(String(256), primary_key=True)
    peer_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    owner_id: Mapped[int] = mapped_column(BigInteger)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    last_update: Mapped[int] = mapped_column(BigInteger)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id"), nullable=True)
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


class TrainingSession(Base):
    """A scam-simulation practice run. Never written back into the script library."""

    __tablename__ = "training_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    script_id: Mapped[str] = mapped_column(ForeignKey("scripts.id"), index=True)
    difficulty: Mapped[str] = mapped_column(String(8), default="vua")
    mode: Mapped[str] = mapped_column(String(16), default="thu_thach")
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    end_reason: Mapped[str] = mapped_column(String(32), default="")
    stage_index: Mapped[int] = mapped_column(Integer, default=0)
    turn_index: Mapped[int] = mapped_column(Integer, default=0)
    hints_used: Mapped[int] = mapped_column(Integer, default=0)
    events: Mapped[list] = mapped_column(JSON, default=list)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    messages: Mapped[list["TrainingMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="TrainingMessage.seq"
    )


class TrainingMessage(Base):
    __tablename__ = "training_messages"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("training_sessions.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    role: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)
    stage_index: Mapped[int] = mapped_column(Integer, default=0)
    flags: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[TrainingSession] = relationship(back_populates="messages")


class TurnLog(Base):
    """One row per victim reply, so a judge or an operator can audit the pipeline."""

    __tablename__ = "turn_logs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(32), index=True)
    victim_message_id: Mapped[str] = mapped_column(String(32))
    provider: Mapped[str] = mapped_column(String(32))
    mock: Mapped[bool] = mapped_column(Boolean, default=False)
    analyst: Mapped[dict] = mapped_column(JSON)
    planner: Mapped[dict] = mapped_column(JSON)
    safety: Mapped[dict] = mapped_column(JSON)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- Agent B -----------------------------------------------------------------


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
