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

from app.agent.textutil import mask_labeled_otp
from app.agentb.chats import create_chat, receive
from app.agentb.personas import seed_personas
from app.agentb.runner import PartialSend, Runner
from app.agentb.turn import commit_turn, draft_turn
from app.config import get_settings
from app.database import init_database, make_engine, make_session_factory
from app.llm.factory import build_provider
from app.models import Chat, ChatMessage, TelegramBusinessChat, TelegramBusinessReceipt, TelegramDelivery, TelegramInbox, utcnow
from app.agentb.library import seed_scripts
from app.agentb.personas import owner_profile, parse_age, parse_gender

log = logging.getLogger("gianan.telegram")
CONSENT = (
    "Honeypot hỗ trợ trong chat riêng. Chỉ gửi tin nghi vấn bạn muốn phân tích; không gửi OTP, mật khẩu hay giấy tờ thật.\n\n"
    "Sau /accept, các tin bạn gửi sẽ được lưu riêng và chuyển tới nhà cung cấp mô hình AI đã cấu hình để tạo câu gợi ý. "
    "Người vận hành có thể xem để hỗ trợ. Nội dung không tự công bố cho cộng đồng.\n\n"
    "Đóng góp là bước riêng: /donggop cho phép hệ thống dùng lời của kẻ lừa (đã che số, link, tên) để tạo kịch bản chờ người duyệt "
    "trong thư viện cảnh báo. Mặc định tắt. Tắt lại: /donggop_tat.\n\n"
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
        reply += "\nĐóng góp vào thư viện: " + ("đang bật." if inbox and inbox.contribute else "đang tắt.")
        card = (inbox.owner_profile if inbox else None) or {}
        reply += ("\nH nhắn như: " + describe_owner(card) + ". Đổi: /vai.") if card else "\nChưa khai bạn là ai: gửi /vai."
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
            inbox.b_chat_id = None
        reply = "Đã đồng ý xử lý tin bạn chọn. Chuyển tiếp hoặc dán tin nghi vấn vào đây. /new mở cuộc thoại mới; /stop dừng hỗ trợ."
        if not inbox.owner_profile:
            reply += "\n\n" + start_setup(inbox)
    elif command == "/stop":
        if inbox is not None:
            inbox.active = False
        session.execute(sql_update(TelegramBusinessChat).where(TelegramBusinessChat.owner_id == user_id).values(active=False))
        reply = "Đã dừng hỗ trợ. Tin tiếp theo không được đưa vào agent. Lịch sử đã lưu vẫn được giữ riêng; /accept nếu muốn bắt đầu lại."
    elif inbox is None or not inbox.active:
        reply = CONSENT
    elif command == "/vai":
        reply = start_setup(inbox)
    elif inbox.owner_setup and (not command or command == "/boqua"):
        reply = setup_answer(session, provider, inbox, text, skip=command == "/boqua")
    elif not inbox.owner_profile and not command:
        reply = "Trước khi H trả lời thay bạn, cần biết bạn là ai.\n\n" + start_setup(inbox)
    elif command == "/new":
        inbox.conversation_id = None
        inbox.b_chat_id = None
        reply = "Tin tiếp theo sẽ mở cuộc thoại mới. Cuộc thoại cũ vẫn được giữ riêng."
    elif command in {"/donggop", "/donggop_tat"}:
        inbox.contribute = command == "/donggop"
        set_data_use(session, user_id, inbox.contribute)
        reply = ("Đã bật đóng góp. Lời của kẻ lừa trong các chat của bạn (đã che số, link, tên) có thể thành kịch bản chờ người duyệt. "
                 "Tắt: /donggop_tat." if inbox.contribute else "Đã tắt đóng góp. Các chat của bạn chỉ dùng để trả lời riêng.")
    elif command:
        reply = "Lệnh hỗ trợ: /start, /accept, /status, /vai, /new, /donggop, /donggop_tat, /stop."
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


SETUP_QUESTIONS = {
    "gioi": "1/3. Bạn là nam hay nữ?",
    "tuoi": "2/3. Bạn bao nhiêu tuổi? (ví dụ: 65, hoặc: sinh năm 1960)",
    "mo_ta": "3/3. Mô tả sơ bộ về bạn: nghề, hoàn cảnh, cách nhắn tin (ví dụ: bán tạp hóa, ít rành điện thoại). Không muốn thì gửi /boqua.",
}


def start_setup(inbox) -> str:
    """/vai: three short questions so B writes as this user (right age, gender, xưng hô)."""
    inbox.owner_setup = {"buoc": "gioi"}
    return "Để H nhắn tin giống bạn (xưng hô đúng tuổi, đúng giới), trả lời 3 câu ngắn.\n" + SETUP_QUESTIONS["gioi"]


def describe_owner(card: dict) -> str:
    bits = [card.get("gioi", ""), f"{card['tuoi']} tuổi" if card.get("tuoi") else "", card.get("mo_ta_cua_chu", "")]
    return ", ".join(bit for bit in bits if bit)


def setup_answer(session, provider, inbox, text: str, skip: bool = False) -> str:
    state = dict(inbox.owner_setup or {})
    step = state.get("buoc")
    if step == "gioi":
        gioi = parse_gender(text)
        if not gioi:
            return "Mình chưa hiểu. " + SETUP_QUESTIONS["gioi"] + " (trả lời: nam hoặc nữ)"
        state.update(gioi=gioi, buoc="tuoi")
        inbox.owner_setup = state
        return SETUP_QUESTIONS["tuoi"]
    if step == "tuoi":
        tuoi = parse_age(text)
        if not 10 <= tuoi <= 100:
            return "Mình chưa hiểu. " + SETUP_QUESTIONS["tuoi"]
        state.update(tuoi=tuoi, buoc="mo_ta")
        inbox.owner_setup = state
        return SETUP_QUESTIONS["mo_ta"]
    mo_ta = "" if skip else (text or "").strip()[:300]
    inbox.owner_profile = owner_profile(state["gioi"], state["tuoi"], mo_ta, provider)
    inbox.owner_setup = None
    inbox.b_chat_id = None  # the next forwarded message starts a chat with the new identity
    return f"Xong. H sẽ nhắn như: {describe_owner(inbox.owner_profile)}. Đổi lại: /vai. Giờ chuyển tiếp hoặc dán tin nghi vấn vào đây."


def set_data_use(session, user_id: int, contribute: bool) -> None:
    """Apply /donggop to every B chat this user owns: the forwarding chat and business chats."""
    use = "contribute" if contribute else "private"
    ids = [row.b_chat_id for row in session.scalars(select(TelegramBusinessChat).where(TelegramBusinessChat.owner_id == user_id)).all() if row.b_chat_id]
    inbox = session.get(TelegramInbox, str(user_id))
    if inbox is not None and inbox.b_chat_id:
        ids.append(inbox.b_chat_id)
    if ids:
        session.execute(sql_update(Chat).where(Chat.id.in_(ids)).values(data_use=use))


def ensure_chat(session, provider, holder, external_chat_id: str, contribute: bool, profile: dict | None = None) -> Chat:
    chat = session.get(Chat, holder.b_chat_id) if holder.b_chat_id else None
    if chat is None:
        chat = create_chat(session, provider, channel="telegram", external_chat_id=external_chat_id,
                           data_use="contribute" if contribute else "private", profile=profile)
        holder.b_chat_id = chat.id
    return chat


def agent_reply(session, provider, settings, inbox, text):
    """Forwarding mode: answer at once with a suggestion for the user to review."""
    chat = ensure_chat(session, provider, inbox, f"fwd:{inbox.chat_id}", bool(inbox.contribute), inbox.owner_profile)
    receive(session, chat, mask_labeled_otp(text))
    draft = draft_turn(session, chat, provider, settings)
    if draft is None:
        return ""
    sent = commit_turn(session, chat, draft)
    return " ".join(row.content for row in sent)[:3200]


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


def handle_business(factory, provider, settings, update, allowed, api, runner=None):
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
                row.b_chat_id = None
            row.active, row.last_update = True, uid
            session.add(TelegramBusinessReceipt(connection_id=conn, peer_id=peer, message_id=mid))
            return
        if not 0 <= time.time() - msg.get("date", 0) < 86400:
            return
        row.last_update = uid
        session.add(TelegramBusinessReceipt(connection_id=conn, peer_id=peer, message_id=mid))
        chat = ensure_chat(session, provider, row, f"biz:{conn}:{peer}", bool(inbox.contribute), inbox.owner_profile)
        if chat.status != "active":
            return
        receive(session, chat, mask_labeled_otp(text), external_message_id=f"{conn}:{peer}:{mid}")
        chat_id = chat.id
    # The runner gathers consecutive messages and sends once A stops typing.
    if runner is not None:
        runner.notify(chat_id)


HAND_BACK_AFTER = 5


def call_telegram_fresh(token: str, method: str, payload: dict):
    """For runner threads: their own client, so the polling client is never shared."""
    with httpx.Client(timeout=httpx.Timeout(20, connect=10)) as client:
        return call_telegram(client, token, method, payload)


def business_runner(factory, provider, settings, allowed, api) -> Runner:
    """Runner whose sender replies through the Business connection, after re-checking every permission."""
    runner = Runner(factory, provider, settings)

    def parts_of(chat: Chat) -> tuple[str, int] | None:
        match = re.fullmatch(r"biz:(.+):(\d+)", chat.external_chat_id or "")
        return (match.group(1), int(match.group(2))) if match else None

    def permit(chat: Chat) -> bool:
        where = parts_of(chat)
        if where is None:
            return False
        conn, peer = where
        with factory() as session:
            row = session.get(TelegramBusinessChat, (conn, peer))
            if row is None or not row.active or row.b_chat_id != chat.id or row.owner_id not in allowed:
                return False
            inbox = session.get(TelegramInbox, str(row.owner_id))
            if inbox is None or not inbox.active:
                return False
            owner = row.owner_id
            # Not a scam after a while: stop and hand the chat back to the user.
            a_count = session.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.chat_id == chat.id, ChatMessage.role == "A")) or 0
            if a_count >= HAND_BACK_AFTER and chat.risk_level == 0:
                live = session.get(Chat, chat.id)
                live.status = "handed_back"
                row.active = False
                session.commit()
                try:
                    api("sendMessage", {"chat_id": owner, "text": "H đã dừng trả lời thay trong một cuộc chat vì chưa thấy dấu hiệu lừa đảo. Bạn tự trả lời nhé."})
                except RuntimeError:
                    log.warning("Không báo được người dùng về việc trả lại chat.")
                return False
        try:
            live = api("getBusinessConnection", {"business_connection_id": conn})
        except RuntimeError:
            return False
        return (live.get("id") == conn and live.get("is_enabled") is True and (live.get("user") or {}).get("id") == owner
                and (live.get("rights") or {}).get("can_reply") is True)

    def send(chat: Chat, parts: list[str]) -> bool:
        where = parts_of(chat)
        if where is None:
            return False
        conn, peer = where
        for index, part in enumerate(parts):
            try:
                api("sendMessage", {"business_connection_id": conn, "chat_id": peer, "text": part, "link_preview_options": {"is_disabled": True}})
            except Exception:
                if index == 0:
                    raise
                raise PartialSend(index) from None
        return True

    runner.senders["telegram"] = send
    runner.permits["telegram"] = permit
    return runner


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
        seed_scripts(session)
        seed_personas(session)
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
            runner = None
            if settings.telegram_business_enabled:
                runner = business_runner(factory, provider, settings, allowed_ids, lambda method, data: call_telegram_fresh(token, method, data))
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
                                            lambda method, data: call_telegram(client, token, method, data), runner)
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
