# Bot Telegram cho agent B

Bot dùng Bot API (polling), không đăng nhập tài khoản cá nhân, không đọc hộp thư. Chỉ người có ID trong danh sách cho phép mới dùng được. Đã kiểm bằng Telegram giả lập (`scripts/check_telegram.py`); **chưa thử với tài khoản Telegram thật**.

## Hai chế độ

| Chế độ | Cách dùng | Ai nói chuyện với kẻ lừa (A) |
|---|---|---|
| **Business** (honeypot thật) | Người dùng có Telegram Premium kết nối bot vào một chat qua Chat Automation, gõ `/honeypot_on` trong chat đó | **B trả lời thay người dùng** trong chat đó |
| **Chuyển tiếp** | Người dùng chuyển tiếp hoặc dán tin nghi vấn vào chat riêng với bot | Người dùng; bot chỉ trả **câu gợi ý** để người dùng tự quyết định gửi |

### Business

1. Người dùng nhắn `/start` rồi `/accept` cho bot trong chat riêng.
2. Trong Telegram, mở Chat Automation, kết nối bot, chọn đúng chat cần giao, cấp quyền trả lời.
3. Trong chat đó gõ `/honeypot_on` (A nhìn thấy lệnh này). Từ tin kế tiếp của A, B gom các tin A nhắn liền nhau, trả lời một lần theo nhịp gõ của người thật.
4. Ngay trước mỗi lần gửi, bot kiểm lại: chat còn bật, người dùng chưa `/stop`, kết nối Business còn quyền trả lời. Một điều kiện không còn thì bỏ câu đã soạn, không lưu gì.
5. Sau 5 tin của A mà mức nguy cơ vẫn là 0 (không thấy dấu hiệu lừa đảo), B dừng, trả chat lại và nhắn cho người dùng.
6. `/honeypot_off` trong chat đó để dừng chat đó; `/stop` trong chat riêng với bot để dừng tất cả.

### Chuyển tiếp

Gửi tin nghi vấn vào chat riêng với bot. Bot trả lời ngay một câu gợi ý (không gom tin). `/new` mở mạch mới, `/stop` dừng, `/accept` sau khi dừng mở mạch mới.

## Dữ liệu

- Hội thoại Telegram mặc định `private`: chỉ dùng để B trả lời trong chính chat đó. Người vận hành có `ADMIN_TOKEN` xem được qua API để vận hành.
- `/donggop`: người dùng cho phép lời của kẻ lừa trong các chat của mình (đã che số, link, tên) trở thành kịch bản **chờ người duyệt** trong thư viện. `/donggop_tat` để tắt. Đây là bước riêng, tách khỏi `/accept`.
- Mã OTP có nhãn trong tin bị che trước khi lưu.
- Chỉ văn bản tối đa 4.000 ký tự. Ảnh, file, ghi âm, nhóm, tin bị sửa chưa xử lý.

## Cấu hình và chạy

Tạo bot bằng BotFather; với chế độ Business, bật Business Mode cho bot. Không gửi token vào chat hỗ trợ. Điền `.env`:

```dotenv
TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_USER_IDS=123456789,987654321
TELEGRAM_BUSINESS_ENABLED=true
ADMIN_TOKEN=...
```

`TELEGRAM_ALLOWED_USER_IDS` là ID số, phân cách bằng dấu phẩy. Danh sách trống thì worker từ chối chạy. Chế độ Business cần `ADMIN_TOKEN`.

```bash
docker compose --profile telegram up -d          # cùng database và cấu hình model với API
docker compose logs -f honeypot-telegram
```

Chỉ chạy **một** worker cho một bot. Bot đang có webhook thì worker dừng, không tự đổi webhook.

Gom tin chỉnh bằng `B_QUIET_S` (mặc định 4 giây im lặng), `B_GATHER_MAX_S` (12) và `B_DEADLINE_S` (40, quá hạn thì gửi câu giữ chỗ ngắn).

## Kiểm thử

```bash
cd backend && python -m scripts.check_telegram
```

Không gọi mạng. Kiểm danh sách cho phép, chỉ chat riêng, không lưu tin trước khi đồng ý hay sau khi dừng, tách người dùng, chống xử lý lặp, dừng và mở lại, chặn đóng góp khi chưa `/donggop`, bật và tắt `/donggop`, gửi lại khi mạng lỗi mà không lộ token, và chế độ Business: gom hai tin thành một lượt, không gửi khi mất quyền, `/honeypot_off`, trả lại chat không lừa đảo.

## Việc còn lại

- Thử bằng hai tài khoản Telegram thật, đo độ trễ và chỉnh các ngưỡng gom tin.
- Telegram không có khóa chống gửi trùng cho `sendMessage`: nếu Telegram đã nhận mà phản hồi HTTP bị mất, lần thử lại có thể gửi trùng (chế độ chuyển tiếp).
- Zalo chưa có cách chính thức để bot đọc và trả lời chat cá nhân.
