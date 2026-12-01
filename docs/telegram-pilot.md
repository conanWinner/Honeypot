# Bot Telegram nhận tin chuyển tiếp — bản thử riêng

Connector đã có mã và kiểm thử bằng Bot API giả lập. Chưa kết nối thật khi chưa có token và danh sách người dùng được phép. Không dùng Telethon, không đăng nhập tài khoản cá nhân, không đọc hộp thư, không nhắn cho người gửi gốc.

## Luồng dùng

1. Người trong allowlist nhắn `/start` cho bot trong chat riêng.
2. Bot giải thích việc lưu tin được chọn, gửi sang nhà cung cấp AI và quyền xem của người vận hành. `/accept` mới bật xử lý. Tin văn bản trước bước này không được lưu vào hội thoại hoặc đưa vào mô hình; bot chỉ ghi mã update, ID chat và thông báo cần gửi.
3. Người dùng chuyển tiếp hoặc dán tin nghi vấn. Bot gọi cùng agent đang dùng trên web, giữ mạch theo từng người dùng, rồi trả **câu gợi ý để người dùng duyệt** trong chat riêng. Bot không gửi câu đó cho đối phương.
4. `/new` mở mạch mới từ tin tiếp theo; giữ cuộc thoại cũ. `/stop` ngừng xử lý tin mới, giữ lịch sử. `/accept` sau khi dừng sẽ mở một mạch mới.
5. Kênh này chưa mở đóng góp hay công bố dữ liệu. Máy chủ chặn trích xuất kịch bản từ hội thoại có nguồn `telegram_bot`, kể cả qua API quản trị. Cần hoàn thiện đồng ý đóng góp riêng và ẩn danh trước khi mở.

Chỉ hỗ trợ văn bản tối đa 4.000 ký tự. Ảnh, file, ghi âm, nhóm, người ngoài allowlist và các sự kiện chỉnh sửa tin chưa được xử lý. Bot không thể nhận tin trong mọi chat cá nhân chỉ bằng một lần gắn thẻ.

## Cấu hình và chạy

Tạo bot riêng bằng BotFather. Không gửi token vào hội thoại hỗ trợ. Điền trong `.env` ở thư mục gốc:

```dotenv
TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_USER_IDS=
```

`TELEGRAM_ALLOWED_USER_IDS` là ID số của những tài khoản thử đã được chủ bot xác nhận, phân cách bằng dấu phẩy. Không điền username. Danh sách trống thì worker từ chối chạy; không tự mở cho mọi người.

Chạy từ thư mục gốc repo, dùng cùng `DATABASE_URL` và cấu hình model với API:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m scripts.telegram_bot
```

Chỉ chạy **một worker cho một bot**. Worker dùng polling, không cần URL webhook công khai. Nếu bot đang có webhook, worker dừng và không tự thay đổi/xóa webhook; dùng bot riêng hoặc tự quyết định chuyển cấu hình sau khi kiểm tra hệ thống hiện có.

Bot chỉ hoạt động khi lệnh worker đang chạy. `Ctrl+C` dừng worker, giữ dữ liệu. Nếu chưa có khóa mô hình, phản hồi ghi rõ đang mô phỏng.

## Kiểm chứng và giới hạn

```bash
cd backend
.venv/bin/python -m scripts.check_telegram
```

Bài kiểm tra dùng SQLite riêng và `httpx.MockTransport`, không liên lạc Telegram, không xóa fixture. Kiểm tra quyền chat, đồng ý, tách người dùng, chống lặp update sau khi mở lại DB, dừng/tiếp tục, chặn công bố và giữ phản hồi khi mạng lỗi.

Worker ghi phản hồi chờ vào DB trước khi gửi. Mạng lỗi thì thử lại; việc gọi model không lặp lại cho cùng update đã ghi nhận. Telegram không có khóa idempotency cho `sendMessage`: nếu Telegram đã nhận nhưng phản hồi HTTP bị mất, lần thử lại có thể gửi trùng câu gợi ý. Phản hồi chỉ gửi tới chat riêng của chính người dùng; không tự liên lạc người bị nghi vấn.

Đây là bản thử một worker, chưa có hàng đợi theo người dùng hay giới hạn chi phí đủ cho bot công khai. Chưa đo độ trễ hoặc độ ổn định trên Telegram thật. Quyền sở hữu được ràng buộc bằng ID người gửi từ Bot API và allowlist; phần web vẫn chỉ có mã quản trị chung.

## Trả lời thay qua Telegram Business

Tính năng này mặc định tắt. Để thử bằng hai tài khoản do bạn kiểm soát, bật Business Mode cho bot trong BotFather, đặt `TELEGRAM_BUSINESS_ENABLED=true`, cấu hình `ADMIN_TOKEN`, thêm ID của B vào allowlist rồi chạy **một** worker. Trong Telegram của B, mở Chat Automation, kết nối bot, chọn đúng chat thử với A và cấp quyền trả lời.

B gửi `/help` rồi `/accept` trong chat riêng với bot. Trong chat với A, B gửi `/honeypot_on`. A nhìn thấy lệnh này. Từ tin văn bản tiếp theo của A, H lưu lượt hội thoại riêng và gửi câu trả lời qua kết nối Business của B. Nội dung được gửi tới nhà cung cấp mô hình đã cấu hình. Gửi `/honeypot_off` để dừng tại chat đó; gửi `/stop` riêng cho bot để tắt mọi chat của B. Worker xử lý theo thứ tự sự kiện; một lượt đang gửi có thể hoàn tất trước khi lệnh dừng được nhận. Khi mất xác nhận gửi, worker bỏ qua việc gửi lại cùng lượt để tránh nhắn hai lần.

Luồng chuyển tiếp nhận gợi ý vẫn hoạt động độc lập. Không dùng hội thoại Business để xuất bản. Kiểm chứng hiện tại dùng sự kiện và API giả lập; cần kiểm tra bằng hai tài khoản thật trước khi mở rộng.
