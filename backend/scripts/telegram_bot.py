"""Private Telegram forwarding pilot. Run from repo root:

    backend/.venv/bin/python -m scripts.telegram_bot (with PYTHONPATH=backend)

No webhook, user-account login, or automatic replies to the forwarded sender.
"""

import logging
import re
import time
from types import SimpleNamespace

import httpx
from sqlalchemy import func, select, update as sql_update

from app.agent.state import AgentState
from app.agent.textutil import mask_labeled_otp
from app.api.routes import ConversationIn, MessageIn, create_conversation, post_message
from app.config import get_settings
from app.database import init_database, make_engine, make_session_factory
from app.llm.factory import build_provider
from app.models import Conversation, TelegramBusinessChat, TelegramBusinessReceipt, TelegramDelivery, TelegramInbox, utcnow
from app.services.library import seed

log = logging.getLogger("gianan.telegram")
CONSENT = (
    "Honeypot hỗ trợ trong chat riêng. Chỉ gửi tin nghi vấn bạn muốn phân tích; không gửi OTP, mật khẩu hay giấy tờ thật.\n\n"
    "Sau /accept, các tin bạn gửi sẽ được lưu riêng và chuyển tới nhà cung cấp mô hình AI đã cấu hình để tạo câu gợi ý. "
    "Người vận hành có thể xem để hỗ trợ. Nội dung không tự công bố cho cộng đồng. "
    "Chưa có cơ chế đóng góp hay xóa dữ liệu từ bot.\n\n"
    "Đồng ý xử lý dữ liệu: /accept. Xem trạng thái: /status. Dừng nhận tin mới: /stop. /stop không xóa lịch sử đã lưu."
)


def handle_update(session, provider, settings, update: dict, allowed_ids: set[int]):
    """Only authenticated Telegram API updates from allowlisted private chats enter the agent."""
    uid = update.get("update_id")
    message = update.get("message")
    if type(uid) is not int or not 0 <= uid < 2**63 or not isinstance(message, dict):
        return None
    chat, sender = message.get("chat") or {}, message.get("from") or {}
    if not isinstance(chat, dict) or not isinstance(sender, dict):
        return None
    user_id = sender.get("id")
    if (type(user_id) is not int or user_id not in allowed_ids or sender.get("is_bot")
            or chat.get("type") != "private" or type(chat.get("id")) is not int or chat.get("id") != user_id):
        return None
    previous = session.get(TelegramDelivery, uid)
    if previous is not None:
        return previous
    chat_id = str(user_id)
    inbox = session.get(TelegramInbox, chat_id)
    text = message.get("text") or ""
    if not isinstance(text, str):
        text = ""
    text = text.strip()
    command = text.split(maxsplit=1)[0].split("@", 1)[0].lower() if text.startswith("/") else ""
    kind = "notice"
    if command in {"/start", "/help"}:
        reply = CONSENT
        if settings.telegram_business_enabled:
            reply += ("\nKhi đã kết nối Chat Automation và /accept, gửi /honeypot_on trong cuộc chat "
                      "đã chọn để H lưu tin mới, xử lý bằng AI và trả lời thay bạn. "
                      "Gửi /honeypot_off trong chat đó để dừng. Đối phương thấy các lệnh này.")
    elif command == "/status":
        consented = bool(inbox and inbox.active)
        reply = "Hỗ trợ tin chuyển tiếp: " + ("đã bật." if consented else "đang tắt. Gửi /accept để bắt đầu.")
        if settings.telegram_business_enabled and consented:
            count = session.scalar(select(func.count()).select_from(TelegramBusinessChat).where(
                TelegramBusinessChat.owner_id == user_id, TelegramBusinessChat.active.is_(True)))
            reply += f"\nBạn đã giao {count} cuộc chat cho H. Gửi /stop để dừng tất cả."
        else:
            reply += "\nChế độ trả lời thay đang tắt."
    elif command == "/accept":
        if inbox is None:
            inbox = TelegramInbox(chat_id=chat_id, active=True, consent_at=utcnow())
            session.add(inbox)
        elif not inbox.active:
            inbox.active, inbox.consent_at, inbox.conversation_id = True, utcnow(), None
        reply = "Đã đồng ý xử lý tin bạn chọn. Chuyển tiếp hoặc dán tin nghi vấn vào đây. /new mở cuộc thoại mới; /stop dừng hỗ trợ."
    elif command == "/stop":
        if inbox is not None:
            inbox.active = False
        session.execute(sql_update(TelegramBusinessChat).where(TelegramBusinessChat.owner_id == user_id).values(active=False))
        reply = "Đã dừng hỗ trợ. Tin tiếp theo không được đưa vào agent. Lịch sử đã lưu vẫn được giữ riêng; /accept nếu muốn bắt đầu lại."
    elif inbox is None or not inbox.active:
        reply = CONSENT
    elif command == "/new":
        inbox.conversation_id = None
        reply = "Tin tiếp theo sẽ mở cuộc thoại mới. Cuộc thoại cũ vẫn được giữ riêng."
    elif command:
        reply = "Lệnh hỗ trợ: /start, /accept, /status, /new, /stop. Chưa mở đóng góp dữ liệu cho cộng đồng qua bot."
    elif not text or len(text) > 4000:
        reply = "Bản thử nhận tin văn bản tối đa 4.000 ký tự. Hãy dán đoạn cần hỗ trợ; chưa hỗ trợ ảnh, file hoặc ghi âm."
    else:
        suggestion = agent_reply(session, provider, settings, inbox, text)
        mode = "Mô phỏng — chưa gắn mô hình thật.\n" if provider.is_mock else ""
        reply = f"{mode}Gợi ý để bạn duyệt (chưa gửi cho đối phương):\n\n{suggestion}\n\nBạn tự quyết định có gửi hay không. /new: cuộc thoại mới. /stop: dừng hỗ trợ."
        kind = "suggestion"
    delivery = TelegramDelivery(update_id=uid, chat_id=chat_id, reply=reply, kind=kind, status="pending")
    session.add(delivery)
    session.flush()
    return delivery


def agent_reply(session, provider, settings, inbox, text):
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=settings, provider=provider)))
    if inbox.conversation_id is None:
        created = create_conversation(ConversationIn(persona_id="ba-nam", channel="telegram"), request, session)
        inbox.conversation_id = created["id"]
        conversation = session.get(Conversation, created["id"])
        state = AgentState.model_validate(conversation.state)
        state.external_source = "telegram_bot"
        conversation.state = state.model_dump()
    result = post_message(inbox.conversation_id, MessageIn(text=mask_labeled_otp(text)), request, session)
    return result["victim_message"]["content"][:3200]


def call_telegram(client, token: str, method: str, payload: dict):
    """Do not expose exception strings: Telegram URLs contain the bot token."""
    try:
        response = client.post(f"https://api.telegram.org/bot{token}/{method}", json=payload)
        if method == "getBusinessConnection" and response.status_code in {400, 403}:
            return {}
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, dict) or not body.get("ok"):
            raise ValueError("Telegram rejected request")
        return body["result"]
    except (httpx.HTTPError, ValueError, KeyError):
        raise RuntimeError("Telegram chưa trả lời hợp lệ; không ghi URL hoặc token vào log.") from None


def send_pending(factory, client, token: str, allowed_ids: set[int]) -> None:
    with factory() as session:
        rows = session.scalars(select(TelegramDelivery).where(TelegramDelivery.status == "pending").order_by(TelegramDelivery.update_id).limit(20)).all()
        for row in rows:
            inbox = session.get(TelegramInbox, row.chat_id)
            if int(row.chat_id) not in allowed_ids or (row.kind == "suggestion" and (inbox is None or not inbox.active)):
                row.status = "withheld"
                session.commit()
                continue
            call_telegram(client, token, "sendMessage", {
                "chat_id": int(row.chat_id), "text": row.reply,
                "link_preview_options": {"is_disabled": True},
            })
            row.status = "sent"
            session.commit()


def handle_business(factory, provider, settings, update, allowed, api):
    """Single polling worker. Commit before delivery; never retry an ambiguous send."""
    if not settings.telegram_business_enabled:
        return
    connection = update.get("business_connection")
    if isinstance(connection, dict):
        if not connection.get("is_enabled") or not (connection.get("rights") or {}).get("can_reply"):
            with factory.begin() as session:
                session.execute(sql_update(TelegramBusinessChat).where(
                    TelegramBusinessChat.connection_id == connection["id"]).values(active=False))
        return
    msg = update.get("business_message") or {}
    uid, conn = update.get("update_id"), msg.get("business_connection_id")
    chat, sender = msg.get("chat") or {}, msg.get("from") or {}
    peer, author = chat.get("id"), sender.get("id")
    text = msg.get("text")
    mid = msg.get("message_id")
    if (type(uid) is not int or type(mid) is not int or mid <= 0 or not isinstance(conn, str) or not conn or len(conn) > 256
            or chat.get("type") != "private" or type(peer) is not int or peer <= 0
            or type(author) is not int or sender.get("is_bot") or msg.get("sender_business_bot")
            or not isinstance(text, str) or not 0 < len(text.strip()) <= 4000):
        return
    text = text.strip()
    control = author != peer and author in allowed and text in {"/honeypot_on", "/honeypot_off"}
    with factory.begin() as session:
        row = session.get(TelegramBusinessChat, (conn, peer))
        if (row and uid == row.last_update) or session.get(TelegramBusinessReceipt, (conn, peer, mid)):
            return
        if not control and (author != peer or not row or not row.active):
            return
        owner = author if control else row.owner_id
        if row and row.owner_id != owner:
            return
        if control and text == "/honeypot_off":
            if row:
                row.last_update, row.active = uid, False
                session.add(TelegramBusinessReceipt(connection_id=conn, peer_id=peer, message_id=mid))
            return
        inbox = session.get(TelegramInbox, str(owner))
        if owner not in allowed or not inbox or not inbox.active:
            return

        def authorized():
            live = api("getBusinessConnection", {"business_connection_id": conn})
            return (live.get("id") == conn and live.get("is_enabled") is True
                    and (live.get("user") or {}).get("id") == owner
                    and (live.get("rights") or {}).get("can_reply") is True)

        if not authorized():
            if row:
                row.active = False
            return
        if control:
            if row is None:
                row = TelegramBusinessChat(connection_id=conn, peer_id=peer, owner_id=owner)
                session.add(row)
            if not row.active:
                row.conversation_id = None
            row.active, row.last_update = True, uid
            session.add(TelegramBusinessReceipt(connection_id=conn, peer_id=peer, message_id=mid))
            return
        if not 0 <= time.time() - msg.get("date", 0) < 86400:
            return
        row.last_update = uid
        session.add(TelegramBusinessReceipt(connection_id=conn, peer_id=peer, message_id=mid))
        reply = agent_reply(session, provider, settings, row, text)
    if authorized():
        api("sendMessage", {"business_connection_id": conn, "chat_id": peer, "text": reply,
                            "link_preview_options": {"is_disabled": True}})


def main() -> None:
    settings = get_settings()
    token = settings.telegram_bot_token.strip()
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{20,}", token):
        raise SystemExit("Cần TELEGRAM_BOT_TOKEN hợp lệ trong môi trường hoặc .env; không gửi token vào log.")
    try:
        allowed_ids = {int(value.strip()) for value in settings.telegram_allowed_user_ids.split(",") if value.strip()}
    except ValueError:
        raise SystemExit("TELEGRAM_ALLOWED_USER_IDS phải là danh sách ID số, phân cách bằng dấu phẩy.") from None
    if not allowed_ids or any(not 0 < value < 2**63 for value in allowed_ids):
        raise SystemExit("Bản thử bắt buộc có TELEGRAM_ALLOWED_USER_IDS dương; không mở bot cho mọi người.")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    engine = make_engine(settings.database_url)
    init_database(engine)
    factory = make_session_factory(engine)
    provider = build_provider(settings)
    with factory() as session:
        seed(session)
        session.commit()
    # Telegram owns the pending queue; update IDs can restart lower after a week.
    offset = 0
    last_batch = time.monotonic()
    # ponytail: one sequential worker for the private pilot; use a per-chat queue
    # and distributed ownership before running multiple workers or a public bot.
    try:
        with httpx.Client(timeout=httpx.Timeout(35, connect=10)) as client:
            info = call_telegram(client, token, "getWebhookInfo", {})
            if info.get("url"):
                raise SystemExit("Bot đang có webhook. Không tự thay đổi hoặc xóa webhook; dùng bot riêng cho bản thử polling.")
            log.info("Telegram pilot: chỉ chat riêng trong allowlist; chưa mở công bố dữ liệu.")
            types = ["message"]
            if settings.telegram_business_enabled:
                if not settings.admin_token or not call_telegram(client, token, "getMe", {}).get("can_connect_to_business"):
                    raise SystemExit("Cần ADMIN_TOKEN và bật Business Mode trong BotFather.")
                types.extend(["business_connection", "business_message"])
            while True:
                try:
                    send_pending(factory, client, token, allowed_ids)
                    if time.monotonic() - last_batch >= 86400:
                        offset = 0
                    updates = call_telegram(client, token, "getUpdates", {"offset": offset, "timeout": 20, "allowed_updates": types})
                    if not isinstance(updates, list):
                        raise RuntimeError("Telegram update list invalid")
                    if not updates:
                        offset = 0
                    for update in updates:
                        if not isinstance(update, dict) or type(update.get("update_id")) is not int:
                            continue
                        if "message" in update:
                            with factory() as session:
                                handle_update(session, provider, settings, update, allowed_ids)
                                session.commit()
                        elif settings.telegram_business_enabled:
                            handle_business(factory, provider, settings, update, allowed_ids,
                                            lambda method, data: call_telegram(client, token, method, data))
                        offset = update["update_id"] + 1
                        last_batch = time.monotonic()
                        send_pending(factory, client, token, allowed_ids)
                except (httpx.HTTPError, RuntimeError):
                    log.warning("Kết nối Telegram tạm lỗi; giữ phản hồi chờ gửi và thử lại sau.")
                    time.sleep(5)
                except Exception:
                    log.error("Chưa xử lý được lượt; giữ offset để thử lại, không ghi nội dung hội thoại vào log lỗi.")
                    time.sleep(5)
    except KeyboardInterrupt:
        log.info("Đã dừng worker; giữ dữ liệu và phản hồi chưa gửi.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
