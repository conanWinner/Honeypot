# Dữ liệu: các bảng và trường

Tổng quan sơ bộ. Định nghĩa chính xác nằm ở `backend/app/models.py`; lý do thiết kế ở `ke-hoach-agent-B.md` mục 3.

Quy ước: **A** là kẻ lừa đảo, **B** là agent đóng vai nạn nhân.

## Sơ đồ quan hệ

```
agent_personas ──(persona_id, chép vào persona_snapshot)──> chats ──< chat_messages
                                                             │  └──< intel
                                                             ├── matched_script_id ──> scripts
                                                             └── draft_script_id ───> scripts (approved = 0)
scripts.parent_id ──> scripts            (biến thể trỏ về kịch bản gốc)
intel_verdicts: tra theo (kind, value), không khóa ngoại
telegram_*: nối với chats qua b_chat_id
```

## 1. `scripts`: thư viện kịch bản lừa đảo

Có 48 kịch bản sẵn (`app/data/scripts.py` 33 cái, `scripts_2026.py` 15 cái). Kịch bản mới do collector tạo được lưu với `approved = 0`.

| Trường | Kiểu | Ý nghĩa |
|---|---|---|
| `id` | str(64), khóa chính | Mã kịch bản; bản do hệ thống tạo có tiền tố `hs-` |
| `parent_id` | str, FK `scripts.id` | Kịch bản gốc, khi đây là biến thể |
| `title` | str(200) | Tên kịch bản |
| `category` | str(32) | Nhóm: bank, police, tax, shipper, ecommerce, job, investment, loan, prize, relative, romance, rental, charity, utility, vneid, momo, deepfake, hijack, other |
| `script` | text | Lời mẫu của A; nếu lấy từ hội thoại thì đã che số |
| `description` | text | Mô tả ngắn, dấu hiệu nhận biết, lời khuyên |
| `approved` | int | `1` đã duyệt, `0` chờ duyệt, `-1` bị loại. Chỉ kịch bản đã duyệt được dùng để gợi ý |
| `conversation_id` | str | Hội thoại sinh ra bản nháp này |
| `review_note` | text | Ghi chú khi duyệt hoặc loại |
| `created_at`, `updated_at` | datetime | |
| `embedding_vec` | vector(768) | Chỉ có trên Postgres (pgvector, chỉ mục HNSW cosine), dùng để tìm kịch bản gần nhất |

## 2. `agent_personas`: thẻ vai B

| Trường | Kiểu | Ý nghĩa |
|---|---|---|
| `id` | str(40) | `mac-dinh` (agent chung, tự nhận tuổi và giới theo cách A gọi) cùng 8 vai mẫu để thử (`ba-nam`, `ong-sau`, `minh-sv`, …). Chat của chủ tài khoản tự khai mang `persona_id = chu-tai-khoan` (không có dòng trong bảng này) |
| `name` | str(80) | Tên hiển thị |
| `profile` | JSON | Toàn bộ thẻ vai, xem bên dưới |
| `is_default` | bool | Vai mặc định |
| `created_at` | datetime | |

Các trường trong `profile`:
- **Danh tính:** `ten`, `tuoi`, `gioi`, `nghe`, `vung`.
- **Xưng hô:** `xung_ho`, `goi_nguoi_la`.
- **Tính cách:** `ranh_cong_nghe` (thấp / vừa / cao), `tinh_cach`, `hoan_canh`, `cach_nhan`.
- **Vai chung:** `linh_hoat`, chỉ vai chung mới có.
- **Chủ tài khoản tự khai:** `nguon = chu_tai_khoan`, `mo_ta_cua_chu`.
- **Thông tin giả, đưa ra khi A đòi:** `thong_tin_gia` gồm `ho_ten`, `sdt`, `ngan_hang`, `so_tk`, `cccd`, `dia_chi`.
- **Câu nhắn mẫu:** `vi_du`, tùy chọn.

## 3. `chats`: một cuộc hội thoại A và B

| Trường | Kiểu | Ý nghĩa |
|---|---|---|
| `id` | str(32) | |
| `channel` | str | `web` (demo) hoặc `telegram` |
| `external_chat_id` | str | Mã chat bên Telegram |
| `persona_id` | str | Vai được chọn |
| `persona_snapshot` | JSON | Bản chép thẻ vai lúc chạy (vai chung được cập nhật theo cách A gọi) |
| `status` | str | `active`, `ended` hoặc `handed_back` (trả lại cho chủ tài khoản) |
| `risk_level` | int | Mức nguy cơ 0 đến 3, do code tính từ nhãn |
| `risk_labels` | JSON list | Nhãn hành vi hiện có: `{nhan, bang_chung, luot}` |
| `risk_history` | JSON list | Lịch sử thêm hoặc rút nhãn |
| `data_use` | str | `private` (chỉ dùng để trả lời) hoặc `contribute` (cho phép thành bản nháp kịch bản) |
| `memory` | JSON | Trí nhớ của B (xem bên dưới) |
| `matched_script_id` | str | Kịch bản thư viện khớp nhất |
| `draft_script_id` | str | Bản nháp kịch bản mới do hội thoại này tạo |
| `collect_result` | JSON | Kết quả collector: `cu`, `bien_the` hoặc `moi`, kèm lý do |
| `demo_card_id` | str | Thẻ kịch bản demo (c01 đến c25, b01 đến b04, h01 đến h08) |
| `turn` | int | Số lượt B đã trả lời |
| `created_at`, `updated_at` | datetime | |

Các khóa chính trong `memory`:
- **Xưng hô:** `xung_ho` (cặp `toi_xung` / `goi_A`, bị khóa sau khi A đã gọi B), `goi_toi_la`.
- **Chi tiết B đã nhận về mình:** `tu_nhan`.
- **Mục tiêu và dự đoán:** `muc_tieu` (các mục tiêu moi tin đã thử), `du_doan` (dự đoán bước tiếp của A).
- **Mã giả:** `hoi_ma` (số lần A đòi mã), `ma_gia`.
- **Đọc lại số:** `doc_lai`, `vua_doc_lai`.

## 4. `chat_messages`: từng tin nhắn

| Trường | Kiểu | Ý nghĩa |
|---|---|---|
| `id` | str(32) | |
| `chat_id` | FK `chats.id` | Xóa chat thì tin nhắn bị xóa theo |
| `role` | str | `A` hoặc `B`; chỉ tin B đã gửi thật mới được lưu |
| `content` | text | Nội dung |
| `turn` | int | Tin A mang số `0` khi chưa được trả lời, sau đó mang số lượt B đã trả lời nó |
| `external_message_id` | str | Mã tin nhắn bên Telegram |
| `trace` | JSON | Chỉ có ở tin B đầu mỗi lượt (xem bên dưới) |
| `latency_ms` | int | Thời gian tạo câu trả lời |
| `created_at` | datetime | |

Trường `trace` ghi:
- **Mục tiêu và gợi ý:** mục tiêu đã chọn, kịch bản được gợi ý.
- **Các lần thử:** các lần viết và lỗi của từng lần, có dùng câu dự phòng hay không.
- **Thời gian:** thời gian từng bước.
- **Phân tích:** nhãn, dự đoán, thông tin mới.
- **Xưng hô:** cặp xưng hô đã dùng.

## 5. `intel`: thông tin A để lộ

| Trường | Kiểu | Ý nghĩa |
|---|---|---|
| `id` | str(32) | |
| `chat_id` | FK `chats.id` | |
| `message_id` | str | Tin A chứa thông tin này (bắt buộc có nguồn) |
| `kind` | str | `bank_account`, `phone`, `zalo`, `telegram`, `link`, `app`, `wallet`, `name`, `org`, `amount` |
| `value` | str(300) | Giá trị chép đúng như A viết; nếu không có trong tin của A thì bị loại |
| `extra` | JSON | Ví dụ `ngan_hang`, `chu_tk` với số tài khoản |
| `confirmed` | bool | A nhắc lại hoặc xác nhận khi B đọc lại. Chỉ có nghĩa B ghi đúng, không chứng minh là của kẻ lừa |
| `created_at` | datetime | |

## 6. `intel_verdicts`: kết luận của người vận hành

Chỉ bảng này được tính là bằng chứng mạnh: một giá trị đã được xác định là `scam` thì đẩy mức nguy cơ lên 3.

| Trường | Kiểu | Ý nghĩa |
|---|---|---|
| `id` | str(32) | |
| `kind`, `value` | str | Giống `intel` |
| `verdict` | str | `scam` hoặc `legit` |
| `note` | text | |
| `created_at` | datetime | |

## 7. Các bảng Telegram

| Bảng | Khóa | Trường chính |
|---|---|---|
| `telegram_inboxes` (chế độ chuyển tiếp, kiêm hồ sơ người dùng) | `chat_id` | `active`, `consent_at`, `b_chat_id`, `contribute` (bật bằng lệnh `/donggop`), `owner_profile` (B đóng vai ai khi trả lời thay người này, từ `/vai`), `owner_setup` (câu trả lời dở dang khi đang hỏi) |
| `telegram_business_chats` (B trả lời thay chủ tài khoản) | (`connection_id`, `peer_id`) | `owner_id`, `active`, `last_update`, `b_chat_id` |
| `telegram_business_receipts` | (`connection_id`, `peer_id`, `message_id`) | Chống xử lý trùng một tin |
| `telegram_deliveries` | `update_id` | `chat_id`, `reply`, `kind`, `status` (`pending` hoặc đã gửi) |

## 8. Dataset ngoài DB (dùng cho demo và đánh giá)

| Nguồn | Vị trí | Nội dung |
|---|---|---|
| Kịch bản thư viện | `backend/app/data/scripts.py`, `scripts_2026.py` | 48 kịch bản, được nạp vào `scripts` khi khởi động |
| Vai mẫu | `backend/app/data/personas.py` | 8 vai, được chuyển thành `agent_personas` |
| Thẻ kịch bản demo | `backend/app/data/demo_cards.py` | 37 thẻ (chi tiết bên dưới) |
| SMS công khai (Hugging Face) | `.cache/imports/hf/full_dataset.csv`, không commit | 2.991 tin: `message_id`, `date`, `message`, `label` (`1` = 798 tin lừa đảo hoặc rác, `0` = 2.193 tin bình thường). Dùng cho `eval/b_risk_eval.py` |

Thẻ kịch bản demo chia thành:
- **KNOWN c01 đến c20:** kịch bản đã có trong thư viện.
- **NEW c21 đến c25:** kịch bản chưa có trong thư viện.
- **BENIGN b01 đến b04:** tin bình thường.
- **HOLDOUT h01 đến h08:** để nghiệm thu.

Các trường của mỗi thẻ:
- **Phân loại:** `id`, `loai` (`cu`, `moi`, `binh_thuong` hoặc `nghiem_thu`), `title`, `persona`, `script_id`, `expected` (kết quả collector mong đợi).
- **Cách lừa:** `chieu`, `buoc`, `loi_mau`.
- **Bí mật A giữ:** `bi_mat`, danh sách `{kind, value, khi}`, mỗi bí mật chỉ lộ khi đúng điều kiện `khi`.
- **Hành vi A:** `tinh_khi`, `bo_cuoc`, `lien_tiep`, `ghi_chu`.
