# Biến môi trường

Mặc định lấy từ `backend/app/config.py`. `.env.example` liệt kê các biến thường sửa khi chạy thật. Không ghi khóa thật vào repo. Để trống khóa thì API chạy `MockProvider` (model giả).

`docker compose` chỉ đưa vào container `honeypot-api` các biến có mặt trong khối `environment` của `docker-compose.yml`: khóa, `OPENAI_BASE_URL`, `OPENAI_MODEL`, các model theo vai, `LLM_PROVIDER`, các biến Gemini, `ADMIN_TOKEN`, các biến `B_*`, các biến giới hạn lượt và `CORS_ORIGINS`. Service `honeypot-telegram` (profile `telegram`) có khối riêng, gồm các biến `TELEGRAM_*`. Compose đặt cố định `TRUST_PROXY=true`. Biến không nằm trong khối đó dùng mặc định của `config.py` bên trong image, kể cả khi đã sửa trong `.env` trên máy host. `DATABASE_URL` trong Compose trỏ tới `honeypot-db:5432`, không dùng URL localhost của file `.env`.

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `LLM_API_KEY` | trống | Khóa router. `OPENAI_API_KEY` được dùng khi biến này trống |
| `OPENAI_API_KEY` | trống | Bí danh của khóa router |
| `OPENAI_BASE_URL` | `https://rm7g66d.abc-tunnel.us/v1` | Router tương thích OpenAI (9router) |
| `OPENAI_MODEL` | `cx/gpt-6-luna` | Model khi một biến vai để trống. Mọi vai mặc định dùng bậc nhỏ `luna` trên tuyến `cx/`; không dùng bậc `sol`, `astra` |
| `MODEL_PERSONA` | `cx/gpt-6-luna` | Lần gọi chính của agent B, khi `B_MODEL` trống |
| `MODEL_PLANNER` | `cx/gpt-5.6-luna` | Tạo thẻ vai B từ mô tả |
| `MODEL_GUARD` | `cx/gpt-5.6-luna` | Kiểm an toàn câu của B khi luật nghi ngờ; kiểm lại phần che dữ liệu |
| `MODEL_EXTRACT` | `cx/gpt-5.6-luna` | Thu thập kịch bản: xếp cũ / biến thể / mới |
| `MODEL_PERSONA_FALLBACK` | `cx/gpt-5.6-luna` | Một lần đổi vai. Trùng model chính thì bỏ qua |
| `MODEL_PLANNER_FALLBACK` | `cx/gpt-6-luna` | Như trên |
| `MODEL_GUARD_FALLBACK` | `cx/gpt-6-luna` | Như trên |
| `MODEL_EXTRACT_FALLBACK` | `cx/gpt-6-luna` | Như trên |
| `TIMEOUT_PERSONA` | 12 | Giây, lần gọi chính |
| `TIMEOUT_PLANNER` | 18 | Giây |
| `TIMEOUT_GUARD` | 9 | Giây |
| `TIMEOUT_EXTRACT` | 30 | Giây |
| `TIMEOUT_PERSONA_FALLBACK` | 10 | Ngân sách riêng cho lần đổi, không dùng nốt đồng hồ lần chính |
| `TIMEOUT_PLANNER_FALLBACK` | 12 | Giây |
| `TIMEOUT_GUARD_FALLBACK` | 7 | Giây |
| `TIMEOUT_EXTRACT_FALLBACK` | 20 | Giây |
| `B_MODEL` | trống | Model cho lần gọi chính của B. Trống thì dùng `MODEL_PERSONA` và dự phòng của nó. Tuyến `trollllm/gpt-6-luna` cùng model nhưng nhanh hơn khoảng 4 lần khi còn credit (xem `danh-gia-agent-B.md`) |
| `B_MODEL_FALLBACK` | `cx/gpt-6-luna` | Dự phòng khi `B_MODEL` được đặt mà lỗi hoặc hết giờ |
| `B_SPLIT_ANALYSIS` | `false` | `true`: câu trả lời và phân tích là hai lời gọi song song (khoảng 6 giây thay vì 9, nhưng moi được ít hơn khoảng 10 điểm, xem `danh-gia-agent-B.md`) |
| `B_STREAM` | `false` | Chế độ một lần gọi: đọc stream và gửi câu trả lời ngay khi viết xong (nhanh hơn khoảng 2,5 giây, moi kém hơn khi đo) |
| `B_ANALYSIS_WAIT_S` | 15 | Chế độ tách đôi: chờ phần phân tích tối đa bấy nhiêu giây lúc ghi |
| `B_TIMEOUT` | 20 | Giây cho lần gọi chính, mỗi model |
| `B_TEMPERATURE` | 0.6 | |
| `B_QUIET_S` | 4 | Gom tin: A im lặng bấy nhiêu giây thì B trả lời |
| `B_GATHER_MAX_S` | 12 | Gom tin: tối đa bấy nhiêu giây từ tin đầu của cụm |
| `B_DEADLINE_S` | 40 | Từ tin đầu của cụm tới lúc gửi. Quá hạn thì gửi câu giữ chỗ ngắn |
| `B_TYPING_SCALE` | 1 | Nhịp đọc và gõ như người thật. `0` là gửi ngay (kiểm thử, đo) |
| `B_IDLE_COLLECT_S` | 600 | A im lặng bấy nhiêu giây thì chạy thu thập kịch bản |
| `B_COLLECT_INCLUDE_PENDING` | `true` | Thu thập so cả với bản chờ duyệt để không tạo trùng. Bộ đo tắt |
| `B_SIM_MODEL` | `gemini/gemini-3.5-flash-lite` | A giả lập (demo tự động, bộ đo). Nhiều model từ chối đóng kẻ lừa |
| `B_SIM_FALLBACK` | `cx/gpt-6-luna` | Dự phòng cho A giả lập |
| `MODEL_JUDGE` | `cx/gpt-5.6-luna` | Model chấm trong bộ đo. Phải khác model của B |
| `LLM_PROVIDER` | `auto` | `auto` hoặc `openai-compatible`: router, rồi lớp cuối, rồi Gemini nếu có khóa. `gemini`: ngược lại. `mock`: test và demo không khóa |
| `MODEL_LAST_RESORT` | `gemini/gemini-3.5-flash-lite` | Model router thử sau khi model chính và dự phòng của một vai đều lỗi. Nên chọn upstream khác `ag/` và `cx/`. Để trống là tắt lớp này |
| `TIMEOUT_LAST_RESORT` | `8` | Giây cho lớp cuối |
| `GEMINI_API_KEY` | trống | Không bắt buộc. Khóa Google AI Studio gọi thẳng, chỉ thử sau `MODEL_LAST_RESORT`, và cho embedding khi không đi router |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Chat Gemini. `gemini-2.5-flash-lite` bị từ chối vì 404 |
| `GEMINI_MODEL_PREFERRED` | trống | Thử trước, ví dụ `gemini-3.5-flash`. 503, timeout hoặc 404 thì về `GEMINI_MODEL` |
| `GEMINI_MODEL_FALLBACK` | `gemini-2.5-flash` | Model Gemini cuối cùng |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Khi embedding đi Gemini. 768 chiều, chuẩn hóa |
| `EMBED_PROVIDER` | `auto` | `auto`: 9router nếu có khóa router, không thì Gemini. `9router`, `gemini`, hoặc `none` (chỉ từ khóa) |
| `MODEL_EMBED` | `openrouter/openai/text-embedding-3-small` | Gửi `dimensions=768` |
| `MODEL_EMBED_FALLBACK` | trống | Chỉ đặt model cùng không gian vector. Trống thì router lỗi sẽ tìm theo từ khóa |
| `TIMEOUT_EMBED` | 6 | Giây cho một câu. Lô gắn lại được chờ lâu hơn |
| `EMBED_COS_FLOOR` | -1 | Sàn cosine trước khi trộn điểm. `-1` dùng sàn của nhà cung cấp (0.28 với text-embedding-3) |
| `EMBED_COS_SPAN` | -1 | Bề rộng cosine. Giá trị không dương dùng bề rộng của nhà cung cấp (0.5 với text-embedding-3) |
| `ADMIN_TOKEN` | trống | Nếu đặt, mọi API thao tác của B (hội thoại, demo, duyệt kịch bản, xác minh) cần header `X-Admin-Token`. Bắt buộc với Telegram Business |
| `RATE_LIMIT_ENABLED` | `true` | Bật giới hạn lượt cho POST `/api/*`. Yêu cầu kèm đúng `X-Admin-Token` không bị giới hạn |
| `RATE_LLM_PER_MINUTE` | 10 | Lượt gọi model mỗi IP mỗi phút: tin nhắn của A, A giả lập, thu thập, tạo thẻ vai. `0` là không giới hạn |
| `RATE_LLM_PER_DAY` | 200 | Lượt gọi LLM mỗi IP trong 24 giờ gần nhất |
| `RATE_OTHER_PER_MINUTE` | 60 | Các POST còn lại, mỗi IP mỗi phút |
| `LLM_DAILY_REQUESTS` | 3000 | Trần lượt gọi LLM của cả hệ thống mỗi ngày (giờ UTC). Một lượt chat gọi model vài lần, nên đây là trần chi phí thô |
| `TRUST_PROXY` | `false` | Lấy IP người dùng từ header `X-Real-IP` do nginx đặt. Chỉ bật khi API không nhận kết nối trực tiếp từ ngoài, nếu không người dùng tự đặt header để lách giới hạn |
| `CORS_ORIGINS` | trống | Các origin khác được gọi API, phân cách bằng dấu phẩy. Trống là chỉ cùng origin |
| `TELEGRAM_BOT_TOKEN` | trống | Token BotFather; chỉ dùng khi chủ động chạy `scripts.telegram_bot`, không tự bật cùng API |
| `TELEGRAM_ALLOWED_USER_IDS` | trống | Danh sách ID số người thử, phân cách bằng dấu phẩy; bắt buộc với worker. Xem `telegram-pilot.md` |
| `TELEGRAM_BUSINESS_ENABLED` | `false` | Bật chế độ B trả lời thay trong chat Business |
| `DATABASE_URL` | `postgresql+psycopg://gianan:gianan@localhost:5433/gianan` | `postgres://` và `postgresql://` của Render hoặc Railway được đổi sang driver psycopg |
| `LOG_LEVEL` | `INFO` | Mức log |

Đổi `MODEL_EMBED` thì app gắn lại embedding lúc khởi động. Gắn lại tay: `cd backend && python -m app.reembed`, thêm `--all` để xóa rồi gắn lại. 
