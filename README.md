# Honeypot

Honeypot là agent tiếng Việt chống lừa đảo cho MoMo Tech Contest 2026, bảng Anti-fraud. Agent đóng vai nạn nhân (gọi là **B**) khi nói chuyện với kẻ lừa (**A**) trên kênh chat (**T**: Telegram, web). B giữ A nói tiếp, moi thông tin (số tài khoản, số điện thoại, Zalo, link, app), chấm mức nguy cơ lừa đảo có bằng chứng, và nhận ra chiêu mới để đưa vào hàng chờ duyệt của thư viện kịch bản.

Repo chỉ còn ba phần: **agent B**, **kết nối Telegram**, **một màn hình demo**. Giao diện chính thức do nhóm frontend làm riêng, gọi vào API mô tả ở [docs/api.md](docs/api.md). Các tính năng cũ (luyện tập, kiểm tra tin, hồ sơ, xu hướng, bot điện thoại…) đã gỡ ngày 02/12/2026; mô tả và cách lấy lại ở [docs/tinh-nang-da-go.md](docs/tinh-nang-da-go.md). Thiết kế đầy đủ ở [docs/ke-hoach-agent-B.md](docs/ke-hoach-agent-B.md), kết quả đo ở [docs/danh-gia-agent-B.md](docs/danh-gia-agent-B.md).

## Chạy nhanh

Cần Docker. Copy `.env.example` thành `.env` rồi điền khóa router (`LLM_API_KEY` hoặc `OPENAI_API_KEY`). Không có khóa thì API chạy với model giả (mock) để thử luồng, không dùng để đánh giá.

```bash
test -e .env || cp .env.example .env
docker compose up -d --build
```

| Dịch vụ | Địa chỉ |
| --- | --- |
| Màn hình demo | http://localhost:4178 |
| API | http://localhost:8091/api/health (chỉ nghe ở máy chủ) |
| Postgres (pgvector) | `localhost:5433`, user / mật khẩu / db đều là `gianan` |

Bot Telegram chạy riêng, xem [docs/telegram-pilot.md](docs/telegram-pilot.md):

```bash
docker compose --profile telegram up -d
```

Khi đặt `ADMIN_TOKEN`, gửi người dùng thử link `http://<máy chủ>:4178/?ma=<ADMIN_TOKEN>`: trang lưu mã rồi xóa khỏi thanh địa chỉ.

Lần đầu khởi động trên database cũ, API tự chuyển sang cấu trúc mới (bỏ bảng và cột cũ). Sao lưu trước: `docker exec honeypot-db pg_dump -U gianan -d gianan > backup.sql`.

## Agent B làm gì trong một lượt

```
Tin của A (gom các tin nhắn liền nhau)
   │  regex rút ngay số tài khoản, số điện thoại, link… vào bảng intel
   ├─ tìm 3 kịch bản đã duyệt gần nhất (từ khóa + pgvector)
   ▼
Một lần gọi model chính ──► JSON: hành vi của A kèm câu trích, thông tin mới,
   │                             dự đoán chiêu và bước tiếp theo, mục tiêu lượt này, câu trả lời
   ▼
Luật trong code kiểm câu trả lời: không OTP thật, không nhận đã chuyển tiền hay cài app,
   │  không số lạ, không nhắc thứ A chưa đưa, không lặp câu hay lặp cái cớ.
   │  Vi phạm → viết lại một lần; vẫn vi phạm → câu dự phòng hợp vai.
   │  Câu có từ nhạy cảm → thêm một model khác kiểm an toàn.
   ▼
Kiểm lại quyền trả lời và trạng thái dừng → gửi theo nhịp gõ của người thật
   ▼ chỉ sau khi gửi
Ghi tin B, vết suy nghĩ, bộ nhớ, mức nguy cơ
   ▼ chạy nền
Thu thập kịch bản mới nếu được phép và mức nguy cơ ≥ 2
```

- **Vai B** là một thẻ hồ sơ JSON (tuổi, nghề, vùng, cách nhắn, thông tin giả). Có vai mặc định, 8 thẻ mẫu, và tạo thẻ từ vài chữ mô tả. Thẻ lúc hội thoại diễn ra được lưu kèm hội thoại.
- **Chiến thuật**: hợp tác nhưng vướng mắc. B tỏ ra muốn làm theo nhưng gặp trở ngại vô hại, buộc A đưa thêm thông tin. Ưu tiên hỏi cụ thể thứ A vừa nhắc tới.
- **Mức nguy cơ 0–3**: model chỉ gắn nhãn hành vi kèm câu trích nguyên văn; code tính mức. Nhãn rút được khi có bằng chứng mới; mọi thay đổi có lịch sử. Thông tin chỉ "đã xuất hiện" ở hội thoại khác không tính; chỉ thông tin người vận hành xác minh (`intel_verdicts`) mới là bằng chứng mạnh.
- **Tin liên tiếp**: B chờ A im khoảng 4 giây (tối đa 12 giây) rồi trả lời một lần; soạn lại tối đa một lần nếu A nhắn thêm; hạn chót cứng 40 giây. Thời gian model chạy được tính vào nhịp gõ giả lập.
- **Độ trễ**: một lần gọi mất khoảng 9 giây qua router (`cx/`). `B_SPLIT_ANALYSIS=true` tách câu trả lời khỏi phân tích, còn khoảng 6 giây nhưng moi kém hơn; xem [đánh giá](docs/danh-gia-agent-B.md#độ-trễ).
- **Thu thập kịch bản**: chỉ với hội thoại được phép đóng góp. Tìm 5 kịch bản gần nhất rồi model xếp cũ / biến thể / mới. Cũ thì không ghi gì vào thư viện; mới và biến thể thành dòng `approved = 0`, lời A đã che số, link, tên.

## Database

| Bảng | Nội dung |
| --- | --- |
| `agent_personas` | Thẻ vai B (`profile` JSON) |
| `chats` | Hội thoại: kênh, thẻ vai lúc diễn ra, mức nguy cơ, nhãn và lịch sử, quyền dùng dữ liệu (`private`/`contribute`), bộ nhớ của B |
| `chat_messages` | Tin của A và B; `turn` nhóm cụm tin A với câu B trả lời; `trace` là vết suy nghĩ của B |
| `intel` | Thông tin moi được, mỗi dòng trỏ về tin của A sinh ra nó |
| `intel_verdicts` | Người vận hành xác minh một giá trị là của kẻ lừa hay hợp lệ |
| `scripts` | Kịch bản: `title`, `category`, `script` (lời mẫu của A), `description`, `parent_id`, `approved` (0/1/-1), `review_note`, vector |
| `telegram_*` | Đồng ý, chat Business, chống xử lý trùng, hàng gửi |

Thư viện có 48 kịch bản viết tay; 20 trong số đó dùng cho demo.

## Mô hình

Mọi lời gọi đi qua router tương thích OpenAI tại `OPENAI_BASE_URL`.

| Việc | Model | Ghi chú |
| --- | --- | --- |
| Lần gọi chính của B | `cx/gpt-6-luna` (`MODEL_PERSONA`, đổi bằng `B_MODEL`) | dự phòng `cx/gpt-5.6-luna`; khi đặt `B_MODEL` thì dự phòng là `B_MODEL_FALLBACK` |
| Kiểm an toàn khi luật nghi ngờ | `cx/gpt-5.6-luna` (`MODEL_GUARD`) | khác model của B |
| Thu thập kịch bản | `cx/gpt-5.6-luna` (`MODEL_EXTRACT`) | |
| A giả lập (demo, đo) | `gemini/gemini-3.5-flash-lite`, dự phòng `cx/gpt-6-luna` | nhiều model từ chối đóng kẻ lừa; hai model này chịu |
| Chấm khi đo | `cx/gpt-5.6-luna` (`MODEL_JUDGE`) | khác model của B |
| Embedding | `openrouter/openai/text-embedding-3-small`, 768 chiều | lỗi thì tìm theo từ khóa |

## Kiểm thử và đánh giá

```bash
cd backend
pytest                                   # model giả, SQLite
python -m scripts.check_telegram         # Telegram giả lập: đồng ý, chặn đóng góp, Business, gom tin, trả lại chat
python -m eval.b_eval --cards demo --mode scripted --mock --no-judge   # cả vòng trên 25 thẻ, model giả
cd ../frontend && npm run e2e            # màn hình demo bằng Playwright (cần API chạy, xem đầu file e2e/demo.mjs)
```

Đo với model thật (cần khóa, dùng database riêng, không trỏ vào database thật):

```bash
cd backend
EVAL_DATABASE_URL=postgresql+psycopg://gianan:gianan@localhost:5433/gianan_eval \
  python -m eval.b_eval --cards tune --mode model --parallel 4      # 25 thẻ demo + 4 cuộc không lừa đảo
python -m eval.b_eval --cards holdout --mode model                  # bộ nghiệm thu riêng, không dùng khi chỉnh B
python -m eval.b_risk_eval --path ../.cache/imports/hf/full_dataset.csv --per-label 60
```

Bộ đo dùng A giả lập cầm thẻ bí mật (số tài khoản, tên, link… chỉ lộ khi B hỏi đúng), rồi chấm: bí mật B ghi lại được, thông tin ghi sai, lỗi an toàn, câu bịa và câu đáp sai ý (model khác chấm), mục tiêu, dự đoán bước tiếp theo, mức nguy cơ, nhận biết kịch bản cũ / mới, độ trễ. Kết quả ở [docs/danh-gia-agent-B.md](docs/danh-gia-agent-B.md).

## Cấu trúc thư mục

```text
backend/app/agentb/      agent B: turn, runner (gom tin), risk, intel, collector, library, personas, sim, score
backend/app/agent/       hàm dùng chung: luật đầu ra (policy), rút chỉ dấu (casefile), văn bản
backend/app/api/         routes.py (health), b_routes.py (API của B)
backend/app/static/      demo.html, màn hình demo
backend/app/llm/         router, Gemini, mock
backend/app/data/        48 kịch bản, 8 thẻ vai gốc, 37 thẻ kịch bản demo và đo
backend/scripts/         telegram_bot, check_telegram, đọc dữ liệu công khai
backend/eval/            b_eval, b_risk_eval, b_rescore
backend/tests/           pytest
frontend/                nginx cho màn hình demo, e2e Playwright
docs/                    kế hoạch, API, đánh giá, biến môi trường, triển khai, Telegram
```

## An toàn và quyền riêng tư

- B không nhận chuyển tiền, không nhận đã cài app hay bấm link, không đọc OTP thật. Chỉ được đọc mã giả do hệ thống cấp khi A đòi mã nhiều lần. Chỉ nói các số giả trong thẻ vai.
- Hội thoại Telegram mặc định `private`: chỉ dùng để trả lời trong chính chat đó. `/donggop` là bước đồng ý riêng để lời của kẻ lừa (đã che) thành kịch bản chờ duyệt.
- Kịch bản chưa duyệt chỉ dùng để chống tạo trùng, không làm gợi ý cho B.
- Khi đặt `ADMIN_TOKEN`, mọi API thao tác cần header `X-Admin-Token`. POST gọi model bị giới hạn theo IP (10/phút, 200/ngày) và trần 3.000 lượt/ngày cho cả hệ thống; người có mã quản trị không bị giới hạn.
- Postgres và API chỉ nghe ở `127.0.0.1`; mọi truy cập ngoài đi qua nginx.

## Tài liệu

- [docs/ke-hoach-agent-B.md](docs/ke-hoach-agent-B.md): thiết kế, quyết định, câu hỏi đã chốt.
- [docs/danh-gia-agent-B.md](docs/danh-gia-agent-B.md): kết quả đo, so với bản cũ.
- [docs/api.md](docs/api.md): API cho nhóm frontend.
- [docs/telegram-pilot.md](docs/telegram-pilot.md): bot Telegram.
- [docs/bien-moi-truong.md](docs/bien-moi-truong.md), [docs/trien-khai.md](docs/trien-khai.md).
- [docs/tinh-nang-da-go.md](docs/tinh-nang-da-go.md): các tính năng đã gỡ.

## Thư viện mã nguồn mở

Backend: FastAPI, Uvicorn, SQLAlchemy, psycopg, pgvector, Pydantic, pydantic-settings, google-genai, openai, httpx, python-dotenv, pytest. Màn hình demo: HTML và JavaScript thuần. Kiểm thử giao diện: Playwright. Hạ tầng: Postgres 16 (`pgvector/pgvector`), nginx.

## Công cụ AI đã dùng

Mục này khai báo theo yêu cầu cuộc thi.

- Agent B, A giả lập, kiểm an toàn, thu thập kịch bản và chấm khi đo đi qua router tương thích OpenAI tại `OPENAI_BASE_URL` (bảng Mô hình ở trên). Embedding `openrouter/openai/text-embedding-3-small`.
- Bản đầu của mã nguồn được viết bằng Cursor (mô hình Grok 4.7) trên Cursor cloud agent. OpenAI Codex hỗ trợ soát mã, tích hợp Telegram, kiểm tra phân quyền và góp ý kế hoạch agent B.
- Claude Code (Claude Opus 5.5) viết lại agent B, bộ đo, màn hình demo, việc thu gọn repo và tài liệu này (01–02/12/2026).
