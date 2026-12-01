# Các tính năng đã gỡ

Ngày 02/12/2026 repo được thu gọn về agent B, kết nối Telegram và một màn hình demo ([kế hoạch](ke-hoach-agent-B.md), mục 13). Các tính năng dưới đây đã bỏ khỏi mã nguồn.

**Lấy lại:** mọi thứ còn nguyên ở tag git `truoc-thu-gon` (bản `main` ngay trước khi gỡ).

```bash
git checkout truoc-thu-gon -- backend/app/services/training.py   # lấy lại một file
git switch -c xem-ban-cu truoc-thu-gon                          # xem cả bản cũ
```

**Dữ liệu:** database được sao lưu bằng `pg_dump` trước khi chuyển cấu trúc (01/12/2026, lưu ngoài repo, ở `~/honeypot-backups/gianan-truoc-thu-gon-20261201.sql` trên máy vận hành). Khi API mới khởi động trên database cũ, các bảng `conversations`, `messages`, `personas`, `turn_logs`, `training_sessions`, `training_messages` và các cột cũ của `scripts` bị bỏ (mã: `backend/app/agentb/migrate.py`).

## Agent cũ (Giả Nạn bốn vai)

Mỗi lượt gọi bốn vai model: analyst (phân tích, chạy song song với planner), planner (chọn mục tiêu), persona (viết câu), guard (kiểm an toàn, có lượt bỏ qua). Có playbook theo nhóm chiêu, đọc lại số tài khoản, hỏi cách nhận tiền khác, khép kịch bản khi khớp ổn định, trích kịch bản qua hàng chờ với ba loại new_root / variant / duplicate.

- Mã: `backend/app/agent/orchestrator.py`, `backend/app/data/playbooks.py`, `backend/app/services/{library,matching,draft}.py`, `backend/app/channels/`.
- Tài liệu cũ: `docs/kien-truc-chi-tiet.md`, `docs/cai-tien-agent.md`, `docs/ke-hoach-kich-ban-moi.md`.
- Bộ đo cũ: `backend/eval/run.py`, `backend/eval/scenarios.py` (A đọc lời soạn sẵn).
- Đã thay bằng agent B (`backend/app/agentb/`). Số đo so sánh ở [danh-gia-agent-B.md](danh-gia-agent-B.md).
- Các hàm vẫn dùng lại: luật đầu ra (`agent/policy.py`), rút chỉ dấu (`agent/casefile.py`), giọng văn (`agent/humanize.py`).

## Kiểm tra một tin nhắn

Người dùng dán tin, số điện thoại, số tài khoản, link hoặc ví; trả về điểm rủi ro theo từ khóa, kịch bản khớp, cờ đỏ, lời khuyên, và nút giao cuộc thoại cho agent.

- Mã: `backend/app/services/checker.py`, `backend/app/services/risk.py`, route `/api/check`, `/api/check/handoff`; trang `/` và `/bao-cao` của frontend.
- Thay thế: mức nguy cơ của agent B (nhãn hành vi kèm câu trích), xem [ke-hoach-agent-B.md](ke-hoach-agent-B.md) mục 7.

## Luyện tập, trắc nghiệm, mô phỏng

Mô phỏng hội thoại trên kịch bản đã xuất bản, chín nhóm, ba độ khó, chế độ Học hoặc Thử thách, chấm điểm theo luật, trắc nghiệm tám câu. Phiên quá 7 ngày tự dọn.

- Mã: `backend/app/services/training.py`, `backend/app/api/training.py`, `backend/app/data/quiz_bank.py`, `backend/app/data/quiz_safe.py`; các trang `/luyen-tap` của frontend.

## Hồ sơ, mạng lưới chỉ dấu, nơi nhận tiền

Hồ sơ tố giác từ một hội thoại (nơi nhận tiền, link, kênh liên lạc, dòng thời gian, mã băm SHA-256, xuất PDF/JSON); đồ thị chỉ dấu dùng chung giữa các hội thoại; danh sách nơi nhận tiền gộp theo số, xuất CSV.

- Mã: `backend/app/services/dossier.py`, `backend/app/services/intel.py`; trang `/phan-tich/ho-so`, `/phan-tich/mang-luoi`, `/phan-tich/noi-nhan-tien`.
- Một phần đã có lại ở dạng gọn: bảng `intel` (mỗi thông tin trỏ về tin nguồn) và `intel_verdicts` (người vận hành xác minh).

## Xu hướng, thẻ cảnh báo, chiêu mới ghi nhận

Số vụ theo loại, tháng, thương hiệu; thẻ cảnh báo có nguồn báo chí; mục "chiêu mới" trên trang chủ.

- Mã: `backend/app/services/trends.py`, `backend/app/data/warnings.py`, route `/api/trends`, `/api/warnings`, `/api/library/fresh`; trang `/xu-huong`, `/canh-bao`.

## Trang demo giám khảo cũ và frontend React

Phòng phân tích với chín kịch bản demo, "vòng chiêu mới năm bước", nút đặt lại demo; 20 trang React (Vite, Tailwind, Radix), trang giới thiệu `/gioi-thieu`, trang `/bi-lua`.

- Mã: `backend/app/services/demo.py`, `frontend/src/`; kịch bản trình bày: `docs/kich-ban-demo.md`; định hướng sản phẩm: `docs/dinh-huong-san-pham.md`.
- Thay thế: màn hình demo một trang `backend/app/static/demo.html` với 25 kịch bản. Giao diện chính thức do nhóm frontend làm riêng theo [api.md](api.md).

## Bot điện thoại

Chuyển cuộc gọi đang nghe sang máy nhánh 700 trên tổng đài Asterisk, nhận dạng giọng nói (faster-whisper), trả lời bằng giọng nói. Đã thử trên tổng đài nội bộ, chưa chạy với nhà mạng.

- Mã: `backend/scripts/phone_bot.py`, `backend/scripts/check_phone.py`, `backend/app/channels/voice.py`, `telephony/extensions-honeypot.conf`, `backend/requirements-voice.txt`; tài liệu: `docs/dien-thoai.md`.

## Kiểm tra an toàn tổng hợp

Script tạo SQLite riêng để kiểm tra route được bảo vệ, bản chưa duyệt, lưu dữ liệu đã che, CSV và việc dọn phiên luyện tập.

- Mã: `backend/scripts/check_safety.py`. Phần còn liên quan đã chuyển vào `backend/tests/test_agentb.py` và `backend/scripts/check_telegram.py`.

## Nhập dữ liệu công khai vào hàng chờ

Bản cũ đưa tin nhắn từ bộ dữ liệu công khai vào hàng chờ duyệt như kịch bản thô. Bản mới chỉ đọc dữ liệu, giữ cả hai nhãn, để đo mức nguy cơ (`backend/eval/b_risk_eval.py`).

## Tài liệu đã bỏ

`docs/cai-tien-agent.md`, `docs/dien-thoai.md`, `docs/dinh-huong-san-pham.md`, `docs/ke-hoach-kich-ban-moi.md`, `docs/kich-ban-demo.md`, `docs/kien-truc-chi-tiet.md`, `docs/pipeline-tin-nhan.md`. Tất cả còn ở tag `truoc-thu-gon`.
