"""Run from backend: python -m scripts.check_telegram. No Telegram network or deletion."""

import tempfile
from pathlib import Path

import httpx
from sqlalchemy import func, select

from app.config import Settings
from app.database import init_database, make_engine, make_session_factory
from app.llm.mock import MockProvider
from app.agentb.collector import maybe_collect, should_collect
from app.agentb.personas import seed_personas
from app.models import Chat, ChatMessage, Script, TelegramBusinessChat, TelegramDelivery, TelegramInbox
from app.agentb.library import seed_scripts
from scripts.telegram_bot import business_runner, handle_business, handle_update, send_pending


def check() -> None:
    folder = Path(tempfile.mkdtemp(prefix="honeypot-telegram-"))
    engine = make_engine(f"sqlite+pysqlite:///{folder / 'fixtures.sqlite'}")
    init_database(engine)
    factory = make_session_factory(engine)
    settings = Settings(_env_file=None, llm_provider="mock", llm_api_key="", openai_api_key="", gemini_api_key="",
                        telegram_business_enabled=True, b_quiet_s=0.3, b_gather_max_s=2, b_typing_scale=0, b_deadline_s=20)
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
        seed_scripts(session)
        seed_personas(session)
        for payload in [update(0, "ignored", 303), update(1, "ignored", chat_type="group"), {"update_id": 2, "message": {"chat": []}}, {"update_id": -1, "message": {}}, {"update_id": 2**64, "message": {}}]:
            assert handle_update(session, provider, settings, payload, allowed) is None
        assert session.scalar(select(func.count()).select_from(TelegramDelivery)) == 0
        session.commit()
    notice = process(10, "Do not store this secret before consent")
    assert "Do not store" not in notice.reply
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Chat)) == 0
        assert session.scalar(select(func.count()).select_from(ChatMessage)) == 0
        assert session.get(TelegramInbox, "101") is None
    asked = process(11, "/accept")
    assert "nam hay nữ" in asked.reply
    # Before answering, a forwarded message does not reach the agent.
    early = process(1101, "Chú chuyển tiền ngay")
    assert "nam hay nữ" in early.reply or "Mình chưa hiểu" in early.reply
    assert "tuổi" in process(1102, "Nam").reply
    assert "Mình chưa hiểu" in process(1103, "không nói").reply
    assert "/boqua" in process(1104, "sinh năm 1960").reply
    done = process(1105, "/boqua")
    assert "nam, 66 tuổi" in done.reply
    with factory() as session:
        inbox = session.get(TelegramInbox, "101")
        assert inbox.owner_profile["gioi"] == "nam" and inbox.owner_profile["tuoi"] == 66 and inbox.owner_setup is None
        assert session.scalar(select(func.count()).select_from(Chat)) == 0
    payload = "Tôi là thiếu tá công an, yêu cầu bác chuyển tiền vào tài khoản giám định. Mã OTP: 493827."
    response = process(12, payload)
    assert response.kind == "suggestion" and "chưa gửi cho đối phương" in response.reply
    with factory() as session:
        first_id = session.get(TelegramInbox, "101").b_chat_id
        chat = session.get(Chat, first_id)
        assert chat.channel == "telegram" and chat.data_use == "private"
        assert chat.persona_id == "chu-tai-khoan" and chat.persona_snapshot["tuoi"] == 66
        before = session.scalar(select(func.count()).select_from(ChatMessage))
        stored = session.scalars(select(ChatMessage.content).where(ChatMessage.chat_id == first_id, ChatMessage.role == "A")).all()
        assert all("493827" not in line for line in stored) and any("[ĐÃ CHE]" in line for line in stored)
        assert len(stored) == 1 and before >= 2
        assert session.scalar(select(func.count()).select_from(Script)) == 48
        chat.risk_level = 3
        allowed_to_collect, why = should_collect(chat)
        assert not allowed_to_collect and "đóng góp" in why
        session.rollback()
    blocked = maybe_collect(factory, provider, first_id, force=True)
    assert blocked["relation"] is None and "đóng góp" in blocked["reason"]
    process(12, payload)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ChatMessage)) == before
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
        assert session.scalar(select(func.count()).select_from(ChatMessage)) == before
    assert sent and all(row["chat_id"] == 101 for row in sent)
    assert not any("Gợi ý để bạn duyệt" in row["text"] for row in sent)
    process(15, "/accept", 202)
    process(1501, "nữ", 202)
    process(1502, "30", 202)
    process(1503, "bán hàng online", 202)
    process(16, payload, 202)
    with factory() as session:
        assert session.get(TelegramInbox, "202").b_chat_id != first_id
        assert session.get(Chat, first_id) is not None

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
        assert session.get(TelegramInbox, "101").b_chat_id != first_id
        assert session.get(Chat, first_id) is not None
    process(19, "/new")
    with factory() as session:
        assert session.get(TelegramInbox, "101").b_chat_id is None
        assert session.scalar(select(func.count()).select_from(Chat)) == 3
    process(20, "/donggop")
    process(21, payload)
    with factory() as session:
        inbox = session.get(TelegramInbox, "101")
        assert inbox.contribute and session.get(Chat, inbox.b_chat_id).data_use == "contribute"
    process(22, "/donggop_tat")
    with factory() as session:
        inbox = session.get(TelegramInbox, "101")
        assert not inbox.contribute and session.get(Chat, inbox.b_chat_id).data_use == "private"
    check_business(factory, provider, settings, allowed)
    engine.dispose()
    print("PASS: allowlist, private chats, consent, no pre-consent/after-stop text storage, per-user isolation, replay protection, stop/resume, publication block, /donggop, delivery retry, token-safe errors, business: batching, permission re-check, /honeypot_off, hand-back.")
    print(f"Fixtures retained: {folder}")


def check_business(factory, provider, settings, allowed) -> None:
    import time

    conn, owner, peer = "conn-test", 101, 777
    calls: list[tuple[str, dict]] = []
    rights = {"can_reply": True}

    def api(method, data):
        calls.append((method, data))
        if method == "getBusinessConnection":
            return {"id": conn, "is_enabled": True, "user": {"id": owner}, "rights": dict(rights)}
        return {"message_id": len(calls)}

    runner = business_runner(factory, provider, settings, allowed, api)
    now = int(time.time())

    def biz(uid, mid, text, author):
        return {"update_id": uid, "business_message": {"business_connection_id": conn, "message_id": mid, "date": now,
                "chat": {"id": peer, "type": "private"}, "from": {"id": author}, "text": text}}

    def sends():
        return [d for m, d in calls if m == "sendMessage" and d.get("business_connection_id") == conn]

    def wait_idle(chat_id, limit=10.0):
        end = time.monotonic() + limit
        time.sleep(0.2)
        while runner.busy(chat_id) and time.monotonic() < end:
            time.sleep(0.1)

    with factory() as session:
        inbox = session.get(TelegramInbox, str(owner))
        inbox.active = True
        session.commit()
    # A message before /honeypot_on is ignored.
    handle_business(factory, provider, settings, biz(100, 1, "Alo chị ơi", peer), allowed, api, runner)
    with factory() as session:
        assert session.get(TelegramBusinessChat, (conn, peer)) is None
    handle_business(factory, provider, settings, biz(101, 2, "/honeypot_on", owner), allowed, api, runner)
    # Two messages in a row: B answers once.
    handle_business(factory, provider, settings, biz(102, 3, "Tôi là thiếu tá công an quận, căn cước của chị liên quan vụ án.", peer), allowed, api, runner)
    handle_business(factory, provider, settings, biz(103, 4, "Chị phải chuyển tiền vào tài khoản giám định 0451000328765 ngay.", peer), allowed, api, runner)
    with factory() as session:
        chat_id = session.get(TelegramBusinessChat, (conn, peer)).b_chat_id
    wait_idle(chat_id)
    with factory() as session:
        b_turns = {row.turn for row in session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "B")).all()}
        a_turns = {row.turn for row in session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "A")).all()}
    assert len(sends()) >= 1 and b_turns == {1} and a_turns == {1}, (sends(), b_turns, a_turns)
    # Replay of the same Telegram message is ignored.
    handle_business(factory, provider, settings, biz(103, 4, "Chị phải chuyển tiền vào tài khoản giám định 0451000328765 ngay.", peer), allowed, api, runner)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "A")) == 2
    # Rights revoked between drafting and sending: nothing is sent, nothing is stored as B.
    rights["can_reply"] = False
    count = len(sends())
    handle_business(factory, provider, settings, biz(104, 5, "Nhanh lên chị, 15 phút nữa là khóa.", peer), allowed, api, runner)
    wait_idle(chat_id)
    assert len(sends()) == count
    with factory() as session:
        assert {row.turn for row in session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "B")).all()} == {1}
    rights["can_reply"] = True
    # /honeypot_off stops replies.
    handle_business(factory, provider, settings, biz(105, 6, "/honeypot_off", owner), allowed, api, runner)
    count = len(sends())
    handle_business(factory, provider, settings, biz(106, 7, "Chị ơi trả lời đi", peer), allowed, api, runner)
    time.sleep(0.8)
    assert len(sends()) == count
    # A friendly chat that never looks like a scam is handed back.
    peer2 = 888

    def biz2(uid, mid, text, author):
        update = biz(uid, mid, text, author)
        update["business_message"]["chat"]["id"] = peer2
        return update

    handle_business(factory, provider, settings, biz2(200, 1, "/honeypot_on", owner), allowed, api, runner)
    with factory() as session:
        friendly = None
    for i, line in enumerate(["Ê lâu quá không gặp", "Dạo này khỏe không", "Cuối tuần đi cà phê không", "Rủ thêm thằng Nam nhé", "Ok vậy chốt sáng chủ nhật"]):
        handle_business(factory, provider, settings, biz2(201 + i, 2 + i, line, peer2), allowed, api, runner)
        with factory() as session:
            friendly = session.get(TelegramBusinessChat, (conn, peer2)).b_chat_id
        wait_idle(friendly)
    with factory() as session:
        assert session.get(Chat, friendly).status == "handed_back"
        assert not session.get(TelegramBusinessChat, (conn, peer2)).active
    assert any(m == "sendMessage" and d.get("chat_id") == owner and "dừng trả lời thay" in d.get("text", "") for m, d in calls)


if __name__ == "__main__":
    check()
