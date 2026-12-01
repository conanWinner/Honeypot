"""Run from backend: python -m scripts.check_telegram. No Telegram network or deletion."""

import tempfile
from pathlib import Path

import httpx
from sqlalchemy import func, select

from app.config import Settings
from app.database import init_database, make_engine, make_session_factory
from app.llm.mock import MockProvider
from app.models import Conversation, Message, Script, TelegramDelivery, TelegramInbox
from app.services.library import finish_conversation, seed
from scripts.telegram_bot import handle_update, send_pending


def check() -> None:
    folder = Path(tempfile.mkdtemp(prefix="honeypot-telegram-"))
    engine = make_engine(f"sqlite+pysqlite:///{folder / 'fixtures.sqlite'}")
    init_database(engine)
    factory = make_session_factory(engine)
    settings = Settings(_env_file=None, llm_provider="mock", llm_api_key="", openai_api_key="", gemini_api_key="")
    provider = MockProvider()
    allowed = {101, 202}
    token = "123456:TELEGRAM_TEST_TOKEN_NEVER_USE_LIVE"

    def update(uid, text, user=101, chat_type="private"):
        return {"update_id": uid, "message": {"text": text, "chat": {"id": user, "type": chat_type}, "from": {"id": user}}}

    def process(uid, text, user=101):
        with factory() as session:
            row = handle_update(session, provider, settings, update(uid, text, user), allowed)
            session.commit()
            return row

    with factory() as session:
        seed(session)
        for payload in [update(0, "ignored", 303), update(1, "ignored", chat_type="group"), {"update_id": 2, "message": {"chat": []}}, {"update_id": -1, "message": {}}, {"update_id": 2**64, "message": {}}]:
            assert handle_update(session, provider, settings, payload, allowed) is None
        assert session.scalar(select(func.count()).select_from(TelegramDelivery)) == 0
        session.commit()
    notice = process(10, "Do not store this secret before consent")
    assert "Do not store" not in notice.reply
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Conversation)) == 0
        assert session.scalar(select(func.count()).select_from(Message)) == 0
        assert session.get(TelegramInbox, "101") is None
    process(11, "/accept")
    payload = "Tôi là thiếu tá công an, yêu cầu bác chuyển tiền vào tài khoản giám định. Mã OTP: 493827."
    response = process(12, payload)
    assert response.kind == "suggestion" and "chưa gửi cho đối phương" in response.reply
    with factory() as session:
        first_id = session.get(TelegramInbox, "101").conversation_id
        conversation = session.get(Conversation, first_id)
        assert conversation.state["external_source"] == "telegram_bot"
        before = session.scalar(select(func.count()).select_from(Message))
        stored = session.scalars(select(Message.content).where(Message.conversation_id == first_id)).all()
        assert all("493827" not in line for line in stored) and any("[ĐÃ CHE]" in line for line in stored)
        assert before == 2
        assert session.scalar(select(func.count()).select_from(Script)) == 48
        try:
            finish_conversation(session, conversation, provider)
        except ValueError as exc:
            assert "Chưa mở đóng góp" in str(exc)
        else:
            raise AssertionError("Telegram publication must remain blocked")
    process(12, payload)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Message)) == before
    process(13, "/stop")
    process(14, "Do not store this after stop")
    sent = []

    def transport(request):
        import json

        assert request.url.host == "api.telegram.org"
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        send_pending(factory, client, token, allowed)
    with factory() as session:
        assert session.get(TelegramDelivery, 12).status == "withheld"
        assert session.scalar(select(func.count()).select_from(Message)) == before
    assert sent and all(row["chat_id"] == 101 for row in sent)
    assert not any("Gợi ý để bạn duyệt" in row["text"] for row in sent)
    process(15, "/accept", 202)
    process(16, payload, 202)
    with factory() as session:
        assert session.get(TelegramInbox, "202").conversation_id != first_id
        assert session.get(Conversation, first_id) is not None

    def broken(request):
        raise httpx.ConnectError(f"Simulated failure with {token}", request=request)

    with httpx.Client(transport=httpx.MockTransport(broken)) as client:
        try:
            send_pending(factory, client, token, allowed)
        except RuntimeError as exc:
            assert token not in str(exc)
        else:
            raise AssertionError("Network failure must preserve pending delivery")
    with factory() as session:
        assert session.get(TelegramDelivery, 15).status == "pending"
    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        send_pending(factory, client, token, allowed)
    with factory() as session:
        assert session.get(TelegramDelivery, 16).status == "sent"
    assert any(row["chat_id"] == 202 and "Gợi ý để bạn duyệt" in row["text"] for row in sent)
    process(17, "/accept")
    process(18, payload)
    with factory() as session:
        assert session.get(TelegramInbox, "101").conversation_id != first_id
        assert session.get(Conversation, first_id) is not None
    process(19, "/new")
    with factory() as session:
        assert session.get(TelegramInbox, "101").conversation_id is None
        assert session.scalar(select(func.count()).select_from(Conversation)) == 3
    engine.dispose()
    print("PASS: allowlist, private chats, consent, no pre-consent/after-stop text storage, per-user isolation, replay protection, stop/resume, publication block, delivery retry, token-safe errors.")
    print(f"Fixtures retained: {folder}")


if __name__ == "__main__":
    check()
