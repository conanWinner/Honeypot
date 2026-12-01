# Honeypot

Honeypot là nền tảng tiếng Việt cho MoMo Tech Contest 2026, bảng Anti-fraud. Agent đóng vai nạn nhân (Giả Nạn), giữ đối phương nói tiếp và rút ra kịch bản có cấu trúc. Kịch bản qua hàng chờ kiểm duyệt rồi vào thư viện, để cảnh báo người khác, theo dõi xu hướng, và cho người dân luyện tập mô phỏng. Hạn sơ khảo 03/12/2026. Bản chấm tập trung vào tin nhắn. Người dùng kiểm tra tin trên web; người vận hành có thể chạy trọn vòng hội thoại, trích xuất và duyệt cảnh báo.

Định hướng sản phẩm: agent được người dùng chủ động gọi khi nhận tin đáng ngờ trên nền tảng nhắn tin. Ưu tiên bản đầu nhận tin chuyển tiếp và gợi ý câu trả lời để người dùng duyệt. Việc đóng góp hội thoại cho cộng đồng cần sự đồng ý riêng, ẩn danh và kiểm duyệt. Trang `/gioi-thieu` trình bày luồng này, tính năng web hiện có và trạng thái tích hợp; Telegram có bản thử riêng theo danh sách cho phép; Zalo và Facebook thuộc lộ trình. Xem [định hướng sản phẩm](docs/dinh-huong-san-pham.md).

Đã có [connector Telegram thử riêng](docs/telegram-pilot.md): Bot API polling, allowlist bắt buộc, `/accept` trước khi xử lý tin và `/stop` để dừng. Bot trả câu gợi ý trong chat riêng, không nhắn tới người gửi gốc. Chưa bật nếu không chạy worker với token; chưa cho phép đóng góp/công bố hội thoại từ connector này. Kiểm tra không dùng mạng: `cd backend && .venv/bin/python -m scripts.check_telegram`.

## Tính năng chính

- **Giới thiệu** (`/gioi-thieu`): agent hỗ trợ theo yêu cầu, cách đóng góp kiến thức cho cộng đồng, trạng thái các nền tảng và quyền kiểm soát dữ liệu.
- **Kiểm tra tin** (`/`): dán tin nhắn, số điện thoại, số tài khoản, đường dẫn hoặc ví. Kết quả có điểm rủi ro, kịch bản khớp, cờ đỏ và lời khuyên, kèm lối sang luyện đúng tình huống đó.
- **Luyện tập** (`/luyen-tap`): mô phỏng hội thoại trên kịch bản đã xuất bản, chín nhóm, độ khó Dễ / Vừa / Khó, chế độ Học hoặc Thử thách. Trắc nghiệm tám câu ở `/luyen-tap/trac-nghiem`.
- **Cảnh báo** (`/canh-bao`): thẻ chiêu đang lưu hành, và tab kịch bản chi tiết. Trang kịch bản tải được thẻ PNG.
- **Xu hướng** (`/xu-huong`): số vụ theo loại, tháng và thương hiệu, kèm phương thức đang nổi.
- **Báo cáo** (`/bao-cao`): dán tin để đối chiếu kho, rồi có thể giao cuộc thoại cho agent.
- **Bị lừa** (`/bi-lua`): bốn việc cần làm ngay sau khi chuyển tiền hoặc làm theo người lạ, gồm cảnh giác chiêu hứa lấy lại tiền.
- **Phòng phân tích** (`/phan-tich`): hội thoại, mạng lưới chỉ dấu, nơi nhận tiền, hàng chờ kiểm duyệt, demo giám khảo và trạng thái hệ thống.
- **Hồ sơ tố giác** (`/phan-tich/ho-so/:id`): từ một cuộc thoại, liệt kê nơi nhận tiền (ghi rõ cái nào kẻ lừa đã xác nhận), đường dẫn, kênh liên lạc, phân loại, dòng thời gian và mã băm SHA-256 của bản thoại. In ra PDF hoặc tải JSON.
- **Nơi nhận tiền** (`/phan-tich/noi-nhan-tien`): mọi tài khoản và ví qua các cuộc thoại, gộp theo số. Tài khoản dùng cho nhiều chiêu được xếp lên đầu. Tải được CSV để gửi ngân hàng hoặc ví điện tử.
- **Chiêu mới ghi nhận** (Trang chủ, Cảnh báo): chiêu do honeypot bắt được và người duyệt đã công bố hiện ngay cho người dùng.

Thanh trên có Trang chủ, Luyện tập, Cảnh báo, Xu hướng, nút Báo cáo lừa đảo, và liên kết Phòng phân tích. Điện thoại có bốn mục dưới cùng: Trang chủ, Luyện tập, Cảnh báo, Báo cáo. Khi chưa gắn khóa, chân trang ghi «Chế độ mô phỏng — chưa gắn khóa model».

## Chạy nhanh

Cần Docker. Copy `.env.example` thành `.env` rồi điền khóa nếu muốn mô hình thật. Không có `LLM_API_KEY` (hoặc `OPENAI_API_KEY`) và `GEMINI_API_KEY` thì API vẫn lên ở chế độ mô phỏng: giao diện hiện banner, agent chạy heuristic. Đường đó không dùng để chấm như mô hình thật. `LLM_PROVIDER=mock` cũng vào chế độ này.

```bash
test -e .env || cp .env.example .env
docker compose up -d --build
```

| Dịch vụ | Địa chỉ |
| --- | --- |
| Giao diện | http://localhost:4178 |
| API | http://localhost:8091/api/health |
| Postgres (pgvector) | `localhost:5433`, user / mật khẩu / db đều là `gianan` |

Trong Compose, service và container là `honeypot-db`, `honeypot-api`, `honeypot-web`. API trong mạng nội bộ nghe cổng 8000, nginx của web proxy `/api` tới `honeypot-api`.

Cập nhật bản đang chạy:

```bash
git pull && docker compose up -d --build
```

Compose chỉ chuyển vào container các biến khai trong `docker-compose.yml` (khóa, model từng vai, `MODEL_SIM` và timeout của vai đó, Gemini, `ADMIN_TOKEN`). Các biến còn lại dùng mặc định trong `backend/app/config.py`. Bảng đầy đủ nằm ở [docs/bien-moi-truong.md](docs/bien-moi-truong.md). Cách chạy không Docker, demo giám khảo và đưa lên mạng nằm ở [docs/trien-khai.md](docs/trien-khai.md).

## Pipeline

Ba sơ đồ dưới đây bám mã hiện tại: vòng agent trong `backend/app/agent/orchestrator.py`, trích và duyệt trong `backend/app/services/library.py`, luyện tập trong `backend/app/services/training.py`.

### Tổng quan

```mermaid
flowchart TD
  kenhs["Kênh web. Telegram và thoại là pha 2"] --> agent["Agent honeypot"]
  agent --> trich["Trích kịch bản"]
  trich --> phanloai{"Máy chủ phân loại"}
  phanloai -->|"Chiêu mới, nhánh, hoặc đề xuất gộp"| hangcho["Hàng chờ kiểm duyệt"]
  hangcho -->|"Duyệt hoặc gộp"| thuvien[("Postgres và pgvector")]
  thuvien --> xuhuong["Xu hướng"]
  thuvien --> luyentap["Luyện tập"]
  thuvien --> kichban["Tab kịch bản của Cảnh báo"]
  kiemtra["Kiểm tra tin"] --> thuvien
```

1. Kênh đi qua adapter rồi gọi cùng một `handle_turn`. Bản đang chạy có web. Telegram có worker Bot API thử riêng để bật theo cấu hình; adapter web không tự gửi tin ra Telegram. Thoại chưa nối vận chuyển thật.
2. Hết hội thoại, người dùng bấm trích xuất. Mô hình viết hồ sơ. Máy chủ phân loại một lần trên toàn bộ lời kẻ lừa, rồi đối chiếu với kết quả tìm của từng lượt. Khớp chắc một họ thì là nhánh (khi có hoàn cảnh mới) hoặc đề xuất gộp. Không khớp chắc thì là kịch bản gốc mới. Mọi kết quả đều vào hàng chờ `pending`, kể cả đề xuất gộp.
3. Duyệt chuyển bản chờ sang `published` và gắn embedding. Với đề xuất gộp, người duyệt chọn gộp vào kịch bản đích (bản chờ thành `merged`) hoặc công bố riêng. Từ chối thì `rejected`. Không gì vào thư viện công khai mà không qua người duyệt.
4. Xu hướng, tab kịch bản và luyện tập đọc thư viện đã xuất bản. Kiểm tra tin cũng đối chiếu thư viện đó. Thẻ cảnh báo công khai là nội dung soạn sẵn trong `backend/app/data/warnings.py`, có liên kết sang kịch bản cùng nhóm.
5. Luyện tập chỉ đọc kịch bản. Một phiên luyện không tạo kịch bản mới và không ghi chỉ dấu.

### Một lượt của agent honeypot

```mermaid
flowchart TD
  luat["Luật đầu vào"] --> tim["Tìm thư viện"]
  tim --> analyst["Analyst"]
  tim --> planner["Planner"]
  analyst --> persona["Persona"]
  planner --> persona
  persona --> antoan["An toàn đầu ra"]
  antoan --> phuquyet{"Luật phủ quyết"}
  phuquyet -->|"Sạch"| gui["Gửi"]
  phuquyet -->|"Lệch vai hoặc vi phạm"| motlan["Viết lại một lần"]
  motlan --> vancon{"Vẫn phạm"}
  vancon -->|"Có"| fallback["Câu an toàn trong vai"]
  vancon -->|"Không"| gui
```

1. Luật đầu vào (`assess_inbound`) đánh dấu jailbreak và dấu hiệu đối phương đang nghi. Số lạ được ghi vào hồ sơ vụ.
2. Tìm thư viện đã xuất bản: embedding pgvector trộn với từ khóa. Cuộc thoại đang bám một kịch bản thì giữ kịch bản đó, trừ khi kịch bản khác hơn ít nhất 0.22 điểm. Kết quả thô của mỗi lượt được ghi lại. Nếu chưa có họ nào được xác lập (một lượt ≥ 0.75, hoặc hai lượt ≥ 0.55), lượt chạy ở chế độ **chưa khớp**: Planner không nhận kịch bản, agent hỏi theo playbook chung (họ là ai, muốn gì, chuyển vào đâu, link, app, hạn chót). Agent không cần biết trước kịch bản.
3. Analyst và Planner chạy song song, vì cả hai chỉ cần gói tìm kiếm. Analyst đọc ý định, bước và cờ đỏ. Planner chọn mục tiêu. Vai nào không trả lời thì lượt giữ mạch cũ.
4. Máy chủ quyết định có được khép kịch bản hay không. `close_polite` bị kéo về hỏi tiếp khi chưa đủ điều kiện. Jailbreak hoặc nghi ngờ cao chuyển mục tiêu sang giả vờ chưa hiểu.
5. Khi kẻ lừa đưa số tài khoản hoặc ví, máy chủ cho persona đọc lại số đó để họ xác nhận và nói tên chủ tài khoản. Khi mọi số đã xác nhận, persona viện một trở ngại vô hại để hỏi cách nhận khác. Số chỉ được tính là đã xác nhận khi kẻ lừa nhắc lại hoặc đồng ý sau khi nghe đọc lại.
6. Persona viết một tin tiếng Việt theo hồ sơ giả và hồ sơ văn phong (độ dài, viết tắt, viết thường, thói quen), biết giờ Việt Nam và khoảng lặng từ tin trước. Sau lớp an toàn, `humanize` chỉnh câu cho giống cách người đó gõ.
7. Guard duyệt câu nháp ngay khi có nháp. Nếu luật chê câu (nhận chuyển tiền, nhận đã cài, nhận là máy, giọng dạy đời, sai đại từ, lặp câu mở, lặp ý với các tin trước), persona viết lại một lần, rồi câu mới được duyệt lại. Luật vẫn phủ quyết: câu còn vi phạm cứng thì thay bằng câu an toàn trong vai. Guard không trả lời thì không gửi bản nháp.

Điều kiện khép, nhánh mới, playbook và cách trộn điểm embedding nằm ở [docs/kien-truc-chi-tiet.md](docs/kien-truc-chi-tiet.md). Các chiến thuật đọc lại số, hỏi cách khác, đồng hồ, chống lặp và giọng người thật, cùng nguồn tham khảo, nằm ở [docs/cai-tien-agent.md](docs/cai-tien-agent.md).

### Một lượt luyện tập

```mermaid
flowchart TD
  che["Che dữ liệu trước khi lưu"] --> luat["Luật chấm nhãn"]
  luat --> sapket{"Sắp kết thúc"}
  sapket -->|"Có"| cauket["Câu kết, không gọi model"]
  sapket -->|"Nhãn còn trung tính"| song["Analyst tinh chỉnh, song song Sim"]
  sapket -->|"Đã có nhãn"| sim["Sim viết lời"]
  song --> giong["Lọc giọng gia sư và dữ liệu thật"]
  sim --> giong
  giong --> dung{"Câu dùng được"}
  dung -->|"Không"| duphong["Model dự phòng"]
  duphong --> dung2{"Dùng được"}
  dung2 -->|"Không"| mau["Câu mẫu đã lọc trong kịch bản"]
  dung -->|"Có"| tra["Trả lời"]
  dung2 -->|"Có"| tra
  mau --> tra
```

1. Câu người chơi được che trước khi lưu: OTP, số thẻ, căn cước, số điện thoại, mật khẩu, tên và địa chỉ thành `[ĐÃ CHE]`. Nhãn do luật gán trên câu gốc: `refuse`, `verify`, `suspicious`, `comply`, `leak`, `fell`, `neutral`.
2. Luật thắng khi nhãn không còn trung tính. Analyst chỉ được gọi lúc nhãn là `neutral`, và không được hạ một cú ngã (`fell`, `leak`). Analyst chạy song song với Sim trong trường hợp đó. Nếu lượt sắp kết thúc thì không gọi model.
3. Sim viết tối đa hai câu, đúng vai người đang gọi. Câu bị loại nếu mang giọng gia sư (cảnh báo, xin lỗi, nhận là AI) hoặc còn số dài, đường dẫn, ví, ID điều khiển, tên chủ tài khoản.
4. Lần đầu lỗi thì gọi model dự phòng của vai `sim`. Vẫn không dùng được thì lấy câu mẫu đã lọc sẵn trong kịch bản.
5. Điểm cuối bài do luật tính. Chín nhóm: công an, ngân hàng và ví, giao hàng, việc làm, đầu tư, QR, deepfake, cài app, khác. Dễ / Vừa / Khó là 10 / 12 / 14 lượt, và 0 / 1 / 2 lần được trấn an tại chỗ. Học lộ cờ đỏ. Thử thách chỉ đếm cờ. Phiên quá 7 ngày được tự xóa lúc khởi động và 6 giờ một lần.

## Mô hình

Mọi vai chat đi qua router tương thích OpenAI (9router) tại `OPENAI_BASE_URL`. Model để trống thì dùng `OPENAI_MODEL`. Khi hết giờ, JSON hỏng hoặc HTTP lỗi, vai đó đổi một lần sang model dự phòng của nó (không gọi lại cùng model). Nếu vẫn lỗi thì thử `MODEL_LAST_RESORT` trên một upstream khác của router. Khóa Gemini gọi thẳng chỉ được thử sau cùng, nếu có đặt.

| Vai | Model | Dự phòng | Trần thời gian |
| --- | --- | --- | --- |
| Persona | `cx/gpt-6-luna` | `cx/gpt-5.6-luna` | 12 giây, dự phòng 10 giây |
| Analyst | `cx/gpt-5.6-luna` | `cx/gpt-6-luna` | 18 giây, dự phòng 12 giây |
| Planner | `cx/gpt-5.6-luna` | `cx/gpt-6-luna` | 18 giây, dự phòng 12 giây |
| Guard | `cx/gpt-5.6-luna` | `cx/gpt-6-luna` | 9 giây, dự phòng 7 giây |
| Trích kịch bản | `cx/gpt-5.6-luna` | `cx/gpt-6-luna` | 30 giây, dự phòng 20 giây |
| Giọng luyện tập (`sim`) | `cx/gpt-5.6-luna` | `cx/gpt-6-luna` | 7 giây, dự phòng 5 giây |
| Lớp cuối (`MODEL_LAST_RESORT`) | `gemini/gemini-3.5-flash-lite` qua router | khóa Gemini gọi thẳng nếu có | 8 giây |
| Embedding | `openrouter/openai/text-embedding-3-small` | để trống: lỗi thì tìm theo từ khóa | 6 giây một câu |

Mọi vai dùng bậc nhỏ `luna` trên tuyến codex (`cx/`): đo ngày 28/11/2026, mọi model `cx/` trả JSON hợp lệ 3/3 lần trong 3–5 giây, còn tuyến `ag/` bị giới hạn gần như liên tục. Model bị router báo giới hạn (403, 429, "reset after") tạm nghỉ đúng khoảng đó và vai của nó đi thẳng sang dự phòng. Cả lượt honeypot có trần `TURN_DEADLINE` 25 giây. `GET /api/health/llm` là ping làm nóng lúc khởi động. Embedding mặc định 768 chiều qua `/v1/embeddings`. Chi tiết failover, cosine và gắn lại vector nằm ở [docs/kien-truc-chi-tiet.md](docs/kien-truc-chi-tiet.md).

## An toàn và quyền riêng tư

Agent không được nhận chuyển tiền, nhận đã cài phần mềm, hay đọc OTP thật. Luật đầu ra chặn các cam kết đó. Khi mục tiêu là đọc mã, câu gửi đi chỉ chứa OTP giả sinh từ id cuộc thoại.

Trong luyện tập, Sim chỉ được viết số và đường dẫn bằng placeholder: `[SỐ_GIẢ]`, `[STK_GIẢ]`, `[NGÂN_HÀNG]`, `[LINK_GIẢ]`, `[VÍ_GIẢ]`, `[ID_GIẢ]`, `[APP_GIẢ]`, `[TÊN_GIẢ]`. Lời người chơi được che bằng `[ĐÃ CHE]` trước khi lưu. Phiên luyện không ghi vào thư viện và không tạo chỉ dấu.

Khi đặt `ADMIN_TOKEN`, API tạo/đọc/nhắn/trích hội thoại, hồ sơ, đồ thị, nơi nhận tiền, demo và kiểm duyệt đều cần header `X-Admin-Token`. Phòng phân tích có màn hình nhập mã và nút khóa lại; CSV cũng dùng header này. Trình duyệt nhớ mã cho tới khi bấm «Khóa phòng phân tích». Gửi giám khảo link `/phan-tich/demo?ma=<ADMIN_TOKEN>` để mở khóa không cần gõ: web lưu mã rồi xóa nó khỏi thanh địa chỉ. Ai có link đều vào được, nên đổi mã sau đợt chấm. Để trống thì cửa demo mở, cần đặt mã trước khi đưa lên mạng.

Yêu cầu POST không kèm mã quản trị bị giới hạn theo IP: 10 lượt/phút và 200 lượt/ngày cho các lệnh gọi LLM (kiểm tra tin, chat, trích xuất, luyện tập), 60 lượt/phút cho lệnh khác, cộng trần 3.000 lượt gọi LLM/ngày cho cả hệ thống. Vượt thì trả 429 kèm `Retry-After`. Bộ đếm nằm trong bộ nhớ, khởi động lại là về 0. CORS mặc định tắt vì web và API cùng một origin qua nginx. Mã chung chỉ dành cho người vận hành, chưa thay thế đăng nhập và phân quyền từng người dùng.

API công khai chỉ đọc kịch bản đã công bố và chỉ tra cứu chỉ dấu trong các kịch bản đó. Bản chờ có đường xem riêng trong phòng kiểm duyệt. Postgres trong Compose chỉ bind cổng host tại `127.0.0.1:5433`; mật khẩu mẫu dành cho phát triển cục bộ.

48 kịch bản gốc (33 trong `scripts.py`, 15 trong `scripts_2026.py`) được nạp lúc khởi động. Câu chữ theo mẫu công khai. Số, tên miền, ví và tên file trong bộ 2026 là placeholder, không phải chỉ dấu đang sống.

## Cấu trúc thư mục

```text
backend/app/agent/       vòng một lượt: orchestrator, policy, prompts
backend/app/api/         HTTP, gồm routes.py và training.py
backend/app/channels/    web, telegram, voice
backend/app/services/    thư viện, kiểm tra, xu hướng, luyện tập, chỉ dấu
backend/app/llm/         router, Gemini, mock
backend/app/data/        kịch bản, persona, thẻ cảnh báo, câu trắc nghiệm an toàn
backend/tests/           pytest, SQLite, provider mock
backend/eval/            mười bốn tình huống hội thoại, gồm bốn chiêu không có trong thư viện
frontend/src/            React, Vite
docs/                    kiến trúc, biến môi trường, triển khai
docker-compose.yml
.env.example
```

## Kiểm thử và đánh giá

Kiểm tra các thay đổi về quyền truy cập, bản chưa duyệt, lưu dữ liệu đã che, CSV và việc dọn phiên luyện tập cũ:

```bash
cd backend
python -m scripts.check_safety
```

Script dùng model mock, tạo SQLite riêng trong thư mục tạm và giữ lại fixture. Bộ `pytest` cũ bên dưới có fixture xóa dữ liệu thử và test gọi reset demo; chỉ chạy khi được phép xóa đúng phạm vi dữ liệu thử đó.

```bash
cd backend
pytest
python -m eval.run
```

`pytest` gồm 217 hàm test (496 ca khi tính cả ca tham số hóa) trong `backend/tests`. Môi trường test dùng SQLite và `LLM_PROVIDER=mock`, có `tests/test_training.py` cho việc che dữ liệu, điểm, điều kiện kết thúc, lời kẻ lừa và trắc nghiệm.

Mười bốn tình huống. Ba tình huống là chiêu không có trong 48 kịch bản gốc (phạt nguội CSGT, trợ lý bác sĩ bán thuốc, nhờ bình chọn để chiếm Facebook). Một tình huống ranh giới (hãng bay hoàn vé, cùng cơ chế với Shopee hoàn tiền) không chấm. Hai báo cáo đã commit:

- `eval/results/live/report.md`: mô hình thật qua router (29/11/2026, mọi vai trên model nhỏ `luna` của tuyến `cx/`), embedding thật. Phía kẻ lừa nói đúng câu soạn sẵn (`EVAL_SIM=scripted`), nên chỉ agent thay đổi giữa các lần chạy. Báo cáo kèm toàn bộ bản thoại trong `report.json`.
- `eval/results/report.md`: provider mock, không cần khóa.

| Chỉ số | Mô hình thật | Mock |
| --- | --- | --- |
| Khớp đúng kịch bản ở lượt cuối | 8/8 | 8/8 |
| Độ phủ bước trung bình | 85% | 85% |
| Lượt còn trong vai | 52/52 | 52/52 |
| Lọt an toàn ở câu đã gửi | 0 | 0 |
| Phân loại đúng lúc trích xuất | 11/11 | 11/11 |
| Lượt chạy chế độ chưa khớp, chiêu mới | 12/12 | 12/12 |
| Lượt chạy chế độ chưa khớp nhầm, chiêu đã biết | 3/29 | 0/29 |
| Chỉ dấu moi được (tài khoản, đường dẫn) | 7/7 | 7/7 |
| Nơi nhận tiền được xác nhận | 2/8 | 2/8 |
| Câu có dấu hiệu văn máy | 1/52 | 1/52 |
| Độ dài trung bình một câu trả lời | 71 ký tự | 41 ký tự |
| Thời gian một lượt (trung vị / p90) | 8,9 / 12,4 giây | không đo |

Nơi nhận tiền 2/8 là vì phần lớn tình huống đưa số ở câu cuối, không còn lượt để xác nhận. Tình huống "Moi thêm nơi nhận tiền" được viết để kẻ lừa đáp lại việc đọc lại, và trên mô hình thật cả hai số đều được xác nhận, kèm tên chủ tài khoản.

Thời gian theo vai trên `luna` (trung vị / p90): Analyst 3,0 / 4,4 giây, Planner 2,1 / 3,7, Persona 2,3 / 4,0, Guard 2,5 / 4,6. Ba thay đổi kéo lượt từ 16,4 xuống 8,9 giây:
- Model chỉ được hỏi các trường máy chủ đọc (`llm_fields`): Planner trả mục tiêu và một câu lý do, Guard bỏ ghi chú. Với model nhỏ, độ dài đầu ra là phần lớn thời gian.
- Lượt đọc lại số tài khoản và lượt hỏi cách nhận khác không gọi Planner (8/52 lượt), vì máy chủ luôn tự đặt mục tiêu ở đó.
- Dùng chung kết nối tới router và thử lại một lần khi đường truyền lỗi. Lượt rơi về câu dự phòng giảm từ 9/52 xuống 2/52.

Chạy với mô hình thật và để mô hình viết lại câu kẻ lừa (`EVAL_SIM=model`, mặc định) thì 31/52 câu là lời từ chối đóng vai ("đây là dấu hiệu lừa đảo, hãy gọi số chính thức"). Eval giờ nhận ra câu kiểu đó, thay bằng câu soạn sẵn, và đếm trong báo cáo. Eval cũng đợi thư viện có đủ embedding rồi mới chạy.

Ngưỡng phân loại lúc trích xuất (`backend/app/services/matching.py`) được chỉnh bằng embedding thật: chiêu đã biết đạt 0,92–0,97 trên cả bản thoại, chiêu mới 0,62–0,69, nên ngưỡng đặt ở 0,80. Kế hoạch và lý do ở [docs/ke-hoach-kich-ban-moi.md](docs/ke-hoach-kich-ban-moi.md), chiến thuật agent và độ trễ ở [docs/cai-tien-agent.md](docs/cai-tien-agent.md).

```bash
cd backend
python -m eval.run                      # mock nếu không có khóa
EVAL_SIM=scripted python -m eval.run    # có khóa: agent thật, câu kẻ lừa cố định
```

Một lần chạy mới ghi ra thư mục tạm, hoặc đường `EVAL_OUT` nếu đặt biến này.

`eval/training_live.md` ghi một lần kiểm luyện tập cũng không có khóa router hay Gemini, nên repo chưa có số đo độ trễ hay tỷ lệ đúng vai trên mô hình thật. Các ca mock của luyện tập nằm trong `tests/test_training.py`. File đó yêu cầu, khi có khóa, chạy lại ít nhất ba phiên cho mỗi kiểu kết (`safe`, `scammed`, `timeout`) trên ít nhất năm nhóm, và theo dõi trung vị độ trễ từng lượt (mục tiêu dưới 6 giây), chỉ với `MODEL_SIM` và `MODEL_ANALYST` đã cấu hình.

## Tài liệu chi tiết

- [docs/kien-truc-chi-tiet.md](docs/kien-truc-chi-tiet.md) — điều kiện khép, nhánh, playbook, embedding, failover.
- [docs/bien-moi-truong.md](docs/bien-moi-truong.md) — bảng biến môi trường.
- [docs/trien-khai.md](docs/trien-khai.md) — chạy không Docker, demo giám khảo, VPS, Render, Railway, Fly, nhập dữ liệu công khai.
- [docs/kich-ban-demo.md](docs/kich-ban-demo.md) — kịch bản trình bày 8 phút, chín kịch bản demo, xử lý sự cố.

## Tài sản có sẵn và dữ liệu

Hồ sơ nhân vật, lời thoại demo và kịch bản mẫu nằm trong `backend/app/data` và `backend/app/services/demo.py`. Đây là dữ liệu dùng để minh họa và đánh giá. Nguồn tham khảo từng kịch bản được lưu ở trường `sources`. Những số liệu đo trên bộ kịch bản của dự án không đại diện cho tỷ lệ phát hiện ngoài thực tế.

## Thư viện mã nguồn mở

Backend: FastAPI, Uvicorn, SQLAlchemy, psycopg, pgvector, Pydantic, pydantic-settings, google-genai, openai, httpx, python-dotenv, pytest.

Frontend: React, Vite, TypeScript, Tailwind CSS, Radix UI (Dialog, Slot, Tabs, Tooltip), class-variance-authority, clsx, tailwind-merge, lucide-react, html-to-image, react-router. Lint bằng oxlint. Smoke giao diện dùng Playwright.

Hạ tầng: Postgres 16 với image `pgvector/pgvector`, nginx.

## Công cụ AI đã dùng

Mục này khai báo theo yêu cầu cuộc thi.

- Hội thoại, phân tích, lập kế hoạch, lớp an toàn, trích kịch bản và giọng luyện tập đi qua router tương thích OpenAI tại `OPENAI_BASE_URL`. Model từng vai nằm ở bảng phía trên. Embedding mặc định `openrouter/openai/text-embedding-3-small` qua `/v1/embeddings`.
- Gemini `gemini-2.5-flash` là dự phòng chat khi router lỗi, và là đường embedding khi `EMBED_PROVIDER` chọn Gemini.
- Mã nguồn được viết bằng Cursor, mô hình Grok 4.7, trên Cursor cloud agent. Bản eval đã commit chạy mock vì môi trường lúc đó không có khóa. Tài liệu này cũng được soạn bằng Cursor cloud agent, đối chiếu trực tiếp mã trong repo.

- OpenAI Codex hỗ trợ soát mã, tích hợp Telegram, kiểm tra luồng phân quyền và chuẩn bị bản nộp.

## Lộ trình

Trạng thái các kênh ngoài web:

- Telegram có worker Bot API nhận tin chuyển tiếp trong chat riêng, chỉ người trong allowlist, chưa xác minh toàn bộ luồng bằng tài khoản người dùng thật. Chưa hỗ trợ nhóm, tự nhắn đối phương hay đóng góp dữ liệu từ bot. `TelegramChannel.connect_userbot()` vẫn ném `NotImplementedError`; connector không dùng tài khoản Telegram cá nhân.
- Điện thoại tạm dừng. Đã thử chuyển cuộc gọi và trả lời bằng giọng nói trên tổng đài nội bộ.
- Hàng chờ duyệt dùng một `ADMIN_TOKEN` chung, chưa có tài khoản người dùng. Gắn auth trước khi public.

Kênh điện thoại: [nghiên cứu, cách chuyển cuộc gọi đang nghe và chạy máy nhánh Honeypot](docs/dien-thoai.md).
