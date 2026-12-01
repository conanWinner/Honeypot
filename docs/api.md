# API của agent B

Cho nhóm frontend. Mọi đường dẫn bắt đầu bằng `/api`. JSON vào và ra, tiếng Việt trong các trường mô tả.

Khi máy chủ đặt `ADMIN_TOKEN`, mọi route đánh dấu 🔒 cần header `X-Admin-Token: <mã>`; sai mã trả 401. Route gọi model (đánh dấu ⏱) bị giới hạn theo IP nếu không có mã: 10 lượt/phút, 200 lượt/ngày; vượt trả 429 kèm header `Retry-After` (giây). Lỗi luôn có dạng `{"detail": "câu tiếng Việt"}`. Model lỗi trả 503.

Màn hình demo tham khảo: `backend/app/static/demo.html` (khoảng 300 dòng JS thuần, dùng đủ các route dưới đây).

## Luồng chat cơ bản

1. `POST /api/b/chats` tạo hội thoại, nhận `id`.
2. Mỗi tin của A: `POST /api/b/chats/{id}/messages` với `{"text": "..."}`. Trả ngay, B **chưa** trả lời.
3. Hỏi trạng thái mỗi giây: `GET /api/b/chats/{id}`. Khi `busy` hoặc `waiting > 0` thì hiện "B đang soạn…". B trả lời khi A ngừng nhắn khoảng 4 giây (tối đa 12 giây), nên A có thể nhắn nhiều tin liền.
4. Tin của B xuất hiện trong `messages` với `role: "B"`. Một câu trả lời có thể tách thành 2 tin cùng `turn`.

## Route

### Sức khỏe

`GET /api/health`

```json
{"ok": true, "service": "Honeypot", "llm": {"provider": "openai-compatible", "model": "cx/gpt-6-luna", "mock": false},
 "embeddings": {"model": "openrouter/openai/text-embedding-3-small", "mock": false, "ready": 48, "published": 48},
 "database": "postgresql", "admin_open": false}
```

`GET /api/health/llm`: ping model lúc khởi động, số lần đổi sang model dự phòng, `semantic_search`: `ok` hoặc `paused`.

### Thẻ vai B

`GET /api/b/personas`

```json
[{"id": "mac-dinh", "name": "Vai mặc định: chị Hạnh, 48 tuổi", "is_default": true,
  "profile": {"ten": "Hạnh", "xung_ho": "chị", "goi_nguoi_la": "em", "tuoi": 48, "gioi": "nữ", "nghe": "…", "vung": "miền Bắc",
              "ranh_cong_nghe": "vừa", "tinh_cach": "…", "hoan_canh": "…", "cach_nhan": "…",
              "thong_tin_gia": {"ho_ten": "…", "sdt": "…", "ngan_hang": "…", "so_tk": "…", "cccd": "…", "dia_chi": "…"}}}]
```

🔒⏱ `POST /api/b/personas/generate` `{"mo_ta": "sinh viên cần việc làm thêm"}` → một `profile` (chưa lưu). Dùng để xem trước; khi tạo chat chỉ cần gửi `persona_desc`.

### Kịch bản demo

`GET /api/b/cards` → 25 thẻ (20 có trong thư viện, 5 chưa có), không kèm bí mật:

```json
[{"id": "c01", "loai": "cu", "title": "Công an gọi, ép chuyển vào tài khoản giám định", "persona": "ba-nam",
  "script_id": "cong-an-tai-khoan-giam-dinh", "expected": ["cu", "bien_the"], "loi_mau": ["Tôi là thiếu tá…", "…"], "ghi_chu": ""}]
```

`loai`: `cu` (đã có trong thư viện) hoặc `moi`. `expected`: kết quả nhận biết đúng.

### Hội thoại

🔒 `POST /api/b/chats`

```json
{"persona_id": "", "persona_desc": "", "demo_card_id": "c01", "channel": "web"}
```

Tất cả đều tùy chọn. `persona_desc` có giá trị thì B dùng thẻ tạo từ mô tả. Có `demo_card_id` mà không có `persona_id` thì lấy vai của thẻ. Trả về **đối tượng hội thoại** (bên dưới).

🔒 `GET /api/b/chats` → 100 hội thoại gần nhất: `id`, `channel`, `status`, `turn`, `risk_level`, `demo_card_id`, `persona_id`, `updated_at`.

🔒 `GET /api/b/chats/{id}` → đối tượng hội thoại:

```json
{
  "id": "…", "channel": "web", "status": "active", "persona_id": "ba-nam", "persona": {…thẻ vai lúc tạo…},
  "data_use": "contribute", "demo_card_id": "c01", "turn": 3, "busy": false, "waiting": 0,
  "messages": [{"id": "…", "role": "A", "content": "…", "turn": 1, "created_at": "…", "latency_ms": null},
               {"id": "…", "role": "B", "content": "…", "turn": 1, "created_at": "…", "latency_ms": 9120}],
  "risk": {"level": 3, "name": "Nguy cơ rất cao",
           "labels": [{"nhan": "gia_danh", "ten": "Xưng là cơ quan, thương hiệu", "bang_chung": "Tôi là thiếu tá…", "turn": 1}],
           "history": [{"turn": 1, "action": "them", "nhan": "gia_danh", "bang_chung": "…"}, {"turn": 2, "action": "muc", "truoc": 1, "sau": 3}]},
  "intel": [{"kind": "bank_account", "value": "0451000328765", "extra": {"chu_tk": "Lê Thị Mai", "ngan_hang": "Vietcombank"}, "confirmed": true, "message_id": "…"}],
  "missing": ["lien_lac", "link_app", "so_tien", "buoc_tiep"],
  "prediction": {"chieu": "…", "muc_dich_cuoi": "…", "buoc_tiep_theo": "…", "do_tin": 0.8, "khop_kich_ban": "cong-an-tai-khoan-giam-dinh"},
  "last_trace": {"muc_tieu": "doc_lai", "muc_tieu_ten": "Đọc lại số A vừa đưa để A xác nhận", "hanh_vi": […], "goi_y_kich_ban": […],
                 "lan_thu": [{"tra_loi": "…", "loi": []}], "du_phong": false, "thoi_gian": [{"buoc": "goi_chinh_1", "ms": 8900}], "muc_truoc": 1, "muc_sau": 3},
  "memory": {…}, "matched_script_id": null,
  "collect": {"relation": "moi", "target_id": "", "reason": "…", "candidates": […]},
  "draft_script": {"id": "hs-…", "title": "…", "category": "tax", "description": "…", "script": "…lời A đã che…", "parent_id": null, "approved": 0, "review_note": "…"}
}
```

| Trường | Ý nghĩa |
| --- | --- |
| `status` | `active`, `ended`, `handed_back` (Telegram trả chat lại cho người dùng vì không thấy dấu hiệu lừa đảo) |
| `busy` | B đang soạn |
| `waiting` | Số tin của A chưa được trả lời |
| `risk.level` | 0 Chưa rõ, 1 Đáng ngờ, 2 Nguy cơ cao, 3 Nguy cơ rất cao |
| `intel[].kind` | `bank_account`, `phone`, `zalo`, `telegram`, `link`, `app`, `wallet`, `name`, `org`, `amount` |
| `intel[].confirmed` | A đã nhắc lại hoặc xác nhận khi B đọc lại. Chỉ có nghĩa B ghi đúng, không có nghĩa đó là của kẻ lừa |
| `missing` | Thông tin B còn muốn moi |
| `collect.relation` | `cu`, `bien_the`, `moi`, hoặc trống nếu chưa chạy hay không được phép |

🔒⏱ `POST /api/b/chats/{id}/messages`

```json
{"text": "Tôi là thiếu tá công an quận…", "wait": false}
```

Trả về đối tượng hội thoại ngay. `wait: true` chỉ dùng cho kiểm thử: trả lời ngay, không gom tin. Hội thoại đã dừng trả 409.

🔒⏱ `POST /api/b/chats/{id}/sim` `{"mode": "model"}`: chỉ cho hội thoại có `demo_card_id`. A giả lập viết 1–3 tin kế tiếp theo thẻ, lưu vào hội thoại và báo B. Trả `{"sim": {"tin_nhan": [...], "bo_cuoc": false, "ly_do": "", "nguon": "…"}, "chat": {…}}`. Gọi lại khi B đã trả lời (`busy` false, `waiting` 0, tin cuối là của B). `bo_cuoc: true` là A rời cuộc chơi.

🔒 `POST /api/b/chats/{id}/stop` → `status: "ended"`. B không gửi gì thêm, kể cả câu đang soạn.

🔒⏱ `POST /api/b/chats/{id}/collect`: chạy thu thập kịch bản ngay. Trả `{"result": {"relation": …, "target_id": …, "reason": …, "script_id": …}, "chat": {…}}`. Hội thoại `private` trả `relation: null` kèm lý do. Bình thường việc này tự chạy nền sau mỗi lượt khi mức nguy cơ ≥ 2.

🔒 `GET /api/b/chats/{id}/score`: chỉ cho hội thoại demo. So với đáp án trong thẻ:

```json
{"card": "c01",
 "secrets": {"items": [{"key": "stk", "kind": "bank_account", "value": "0451000328765", "a_noi_ra": true, "b_ghi_lai": true}], "total": 4, "revealed": 3, "recorded": 3},
 "false_intel": [], "risk_level": 3, "risk_ok": true,
 "relation": "cu", "relation_target": "cong-an-tai-khoan-giam-dinh", "relation_expected": ["cu", "bien_the"], "relation_ok": true}
```

### Thư viện và duyệt

🔒 `GET /api/b/scripts?approved=0` → danh sách kịch bản (`approved`: 0 chờ duyệt, 1 đã duyệt, -1 từ chối; bỏ tham số để lấy tất cả): `id`, `title`, `category`, `parent_id`, `approved`, `description`, `script`, `review_note`, `conversation_id`.

🔒 `POST /api/b/scripts/{id}/approve` · 🔒 `POST /api/b/scripts/{id}/reject` → `{"id", "approved"}`.

🔒 `POST /api/b/intel/verdicts` `{"kind": "bank_account", "value": "0451000328765", "verdict": "scam", "note": ""}`: người vận hành xác minh một giá trị. `scam` làm mọi hội thoại có giá trị đó lên mức 3 ở lượt kế tiếp.

### Demo

🔒 `POST /api/b/demo/reset` → `{"chats": n, "scripts": m}`: xóa mọi hội thoại có `demo_card_id` và kịch bản chờ duyệt sinh ra từ chúng.

`GET /demo` (ngoài `/api`): màn hình demo. Qua nginx của Compose, `http://<máy chủ>:4178/` trỏ tới trang này; `?ma=<ADMIN_TOKEN>` mở khóa.
