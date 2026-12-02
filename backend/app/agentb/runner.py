"""Gather A's consecutive messages, answer once, send like a person (mục 9).

- One turn in flight per chat.
- Gather: wait for b_quiet_s of silence, at most b_gather_max_s from the batch's first message.
- Re-draft at most once when A writes again before B sent.
- Hard deadline b_deadline_s from the batch's first message: past it, send a short holding line.
- B's message, trace and memory are written only after a successful send.
- Right before sending, the chat must still be active and the channel must still allow replies.
"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime, timezone
from typing import Callable

from app.agentb.turn import Draft, commit_turn, draft_turn, fallback_line, history, unanswered
from app.models import Chat

log = logging.getLogger(__name__)

# send(chat, parts) -> bool. allowed(chat) -> bool.
Sender = Callable[[Chat, list[str]], bool]


def _age(created_at: datetime | None) -> float:
    if created_at is None:
        return 0.0
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - created_at).total_seconds()


def typing_seconds(a_text: str, parts: list[str], profile: dict, scale: float) -> float:
    if scale <= 0:
        return 0.0
    from app.agentb.voice import band

    slow = {"thấp": 1.6, "vừa": 1.15, "cao": 0.85}.get((profile or {}).get("ranh_cong_nghe", "vừa"), 1.0)
    # Older people type slower on a phone, teenagers faster (same bands as the writing style).
    slow *= {"gia": 1.4, "trung": 1.0, "tre": 0.9, "teen": 0.8}[band((profile or {}).get("tuoi"))]
    read = min(4.0, 0.03 * len(a_text))
    typed = min(10.0, 0.11 * slow * sum(len(p) for p in parts))
    return scale * (read + typed)


class PartialSend(Exception):
    """A sender delivered only the first `sent` parts before failing."""

    def __init__(self, sent: int):
        super().__init__(f"sent {sent} part(s)")
        self.sent = sent


class Runner:
    def __init__(self, factory, provider, settings):
        self.factory = factory
        self.provider = provider
        self.settings = settings
        self._lock = threading.Lock()
        self._active: set[str] = set()
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="b-draft")
        self.senders: dict[str, Sender] = {"web": lambda chat, parts: True}
        self.permits: dict[str, Callable[[Chat], bool]] = {}
        self.on_sent: list[Callable[[str], None]] = []

    # --- public ---------------------------------------------------------------

    def busy(self, chat_id: str) -> bool:
        with self._lock:
            return chat_id in self._active

    def notify(self, chat_id: str) -> None:
        """A message for this chat was stored. Start a worker unless one is running."""
        with self._lock:
            if chat_id in self._active:
                return
            self._active.add(chat_id)
        threading.Thread(target=self._work, args=(chat_id,), name=f"b-chat-{chat_id[:6]}", daemon=True).start()

    def process_now(self, chat_id: str) -> list[str]:
        """Answer every waiting A message now, no gathering or typing pauses. For tests and eval."""
        with self.factory() as session:
            chat = session.get(Chat, chat_id)
            if chat is None:
                return []
            draft = draft_turn(session, chat, self.provider, self.settings)
            if draft is None:
                return []
            sent = commit_turn(session, chat, draft)
            session.commit()
        self._after_send(chat_id)
        return [row.content for row in sent]

    # --- worker -------------------------------------------------------------------

    def _work(self, chat_id: str) -> None:
        try:
            while self._one_turn(chat_id):
                pass
        except Exception:
            log.exception("Worker của chat %s dừng vì lỗi.", chat_id)
        finally:
            with self._lock:
                self._active.discard(chat_id)
            # A message may have landed between the last check and leaving. A stopped
            # chat stays stopped: its waiting messages are not answered.
            with self.factory() as session:
                chat = session.get(Chat, chat_id)
                if chat is not None and chat.status == "active" and unanswered(session, chat_id):
                    self.notify(chat_id)

    def _gather(self, chat_id: str) -> tuple[float, int] | None:
        """Wait until A stops typing. Returns (age of the batch's first message, batch size)."""
        quiet = float(self.settings.b_quiet_s)
        cap = float(self.settings.b_gather_max_s)
        while True:
            with self.factory() as session:
                batch = unanswered(session, chat_id)
                if not batch:
                    return None
                first_age = _age(batch[0].created_at)
                last_age = _age(batch[-1].created_at)
                size = len(batch)
            if last_age >= quiet or first_age >= cap:
                return first_age, size
            time.sleep(min(0.5, max(0.05, quiet - last_age)))

    def _one_turn(self, chat_id: str) -> bool:
        gathered = self._gather(chat_id)
        if gathered is None:
            return False
        first_age, _ = gathered
        started = time.monotonic() - first_age
        deadline = started + float(self.settings.b_deadline_s)
        redrafted = False
        session = self.factory()
        drafted_at = time.monotonic()
        try:
            while True:
                drafted_at = time.monotonic()
                chat = session.get(Chat, chat_id)
                if chat is None or chat.status != "active":
                    return False
                future = self._pool.submit(self._draft_in_own_session, chat_id)
                remaining = max(1.0, deadline - time.monotonic())
                try:
                    draft = future.result(timeout=remaining)
                except FutureTimeout:
                    log.warning("Chat %s quá hạn chót, gửi câu giữ chỗ.", chat_id)
                    draft = self._holding_draft(session, chat)
                if draft is None:
                    return bool(unanswered(session, chat_id))
                session.expire_all()
                waiting = unanswered(session, chat_id)
                newer = [m for m in waiting if m.id not in set(draft.a_ids)]
                if newer and not redrafted and time.monotonic() < deadline - 8:
                    redrafted = True
                    log.info("Chat %s: A nhắn thêm khi B đang soạn, soạn lại một lần.", chat_id)
                    continue
                break
            chat = session.get(Chat, chat_id)
            pause = typing_seconds("\n".join(m.content for m in waiting if m.id in set(draft.a_ids)), draft.parts, chat.persona_snapshot, float(self.settings.b_typing_scale))
            # A person reads and types while B "thinks": model time counts towards the pause.
            pause = max(0.0, pause - (time.monotonic() - drafted_at))
            pause = min(pause, max(0.0, deadline - time.monotonic() - 0.5))
            if pause > 0:
                time.sleep(pause)
            session.expire_all()
            chat = session.get(Chat, chat_id)
            if chat is None or not self._may_send(chat):
                log.info("Chat %s: đã dừng hoặc mất quyền trả lời, bỏ câu đã soạn.", chat_id)
                return False
            sender = self.senders.get(chat.channel) or self.senders["web"]
            try:
                result = sender(chat, draft.parts)
            except PartialSend as exc:
                log.warning("Gửi tin cho chat %s lỗi sau %d phần.", chat_id, exc.sent)
                result = exc.sent
            except Exception:
                log.warning("Gửi tin cho chat %s lỗi.", chat_id, exc_info=True)
                result = 0
            sent = len(draft.parts) if result is True else 0 if result is False else int(result)
            if sent <= 0:
                return False
            if sent < len(draft.parts):
                # Record exactly what went out, so a retry never sends the first part twice.
                draft.parts = draft.parts[:sent]
            # The model was called on the first batch; answered messages are exactly those.
            commit_turn(session, chat, draft)
            session.commit()
        finally:
            session.close()
        self._after_send(chat_id)
        return True

    def _draft_in_own_session(self, chat_id: str) -> Draft | None:
        with self.factory() as session:
            chat = session.get(Chat, chat_id)
            if chat is None:
                return None
            draft = draft_turn(session, chat, self.provider, self.settings)
            # Drafting writes nothing; drop any autoflushed state.
            session.rollback()
            return draft

    def _holding_draft(self, session, chat: Chat) -> Draft | None:
        batch = unanswered(session, chat.id)
        if not batch:
            return None
        earlier = [m.content for m in history(session, chat.id, 20) if m.role == "B"]
        line = fallback_line(chat.persona_snapshot or {}, earlier, f"{chat.id}:{chat.turn}:hold")
        memory = dict(chat.memory or {})
        return Draft(
            chat_id=chat.id,
            a_ids=[m.id for m in batch],
            parts=[line],
            out={"muc_tieu": "tu_nhien", "tra_loi": line},
            trace={"du_phong": True, "ly_do": "qua_han_chot", "muc_tieu": "tu_nhien"},
            labels=list(chat.risk_labels or []),
            history=[],
            level=chat.risk_level,
            memory=memory,
            facts=[],
            latency_ms=0,
            fallback=True,
        )

    def _may_send(self, chat: Chat) -> bool:
        if chat.status != "active":
            return False
        permit = self.permits.get(chat.channel)
        return permit(chat) if permit else True

    def _after_send(self, chat_id: str) -> None:
        for hook in self.on_sent:
            try:
                hook(chat_id)
            except Exception:
                log.warning("Hook sau khi gửi lỗi.", exc_info=True)
