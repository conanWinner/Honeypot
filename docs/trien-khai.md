# Triển khai

Cách ít phụ thuộc nền tảng nhất là một VPS với Docker.

```bash
git clone <repo>
cp .env.example .env
# điền LLM_API_KEY hoặc OPENAI_API_KEY và ADMIN_TOKEN
docker compose up -d --build
```

- `honeypot-web` (nginx) nghe cổng 4178: `/` là màn hình demo, `/api` chuyển tới API. Sửa Compose nếu muốn cổng 80.
- API chỉ nghe ở `127.0.0.1:8091`; mọi truy cập ngoài đi qua nginx, nên giới hạn lượt theo IP mới đúng.
- Dữ liệu nằm ở volume `pgdata`. Cập nhật: `git pull && docker compose up -d --build`.
- Bot Telegram: `docker compose --profile telegram up -d`, xem [telegram-pilot.md](telegram-pilot.md).
- Biến Compose chuyển vào container: [bien-moi-truong.md](bien-moi-truong.md).

## Nâng cấp từ bản trước agent B

Lần đầu khởi động, API tự chuyển database: điền cột mới cho `scripts`, bỏ các cột và bảng cũ, xóa vector cũ để gắn lại. **Sao lưu trước:**

```bash
docker exec honeypot-db pg_dump -U gianan -d gianan > honeypot-backup-$(date +%F).sql
git pull && docker compose up -d --build
docker compose logs honeypot-api | grep "chuyển database"
```

## Gửi link cho người thử

`https://<tên miền>/?ma=<ADMIN_TOKEN>`. Trang lưu mã trong trình duyệt rồi xóa khỏi thanh địa chỉ. Mã vẫn nằm trong log truy cập của nginx, nên đổi `ADMIN_TOKEN` sau đợt thử.

Trên màn hình demo: chọn một trong 25 kịch bản rồi **Xem tự động** (A giả lập chat với B, tạm dừng hoặc giành quyền được), hoặc **Tự chat** để tự đóng A. Bấm **Thu thập ngay** để xem B xếp kịch bản cũ / mới, **Chấm** để so với đáp án. **Đặt lại demo** xóa hội thoại demo và bản nháp sinh ra từ chúng.

## Không dùng Docker

Chỉ để phát triển.

```bash
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --port 8091      # DATABASE_URL trỏ Postgres có extension vector
```

Mở `http://localhost:8091/demo`. SQLite chỉ dùng cho pytest và bộ đo khi không đặt `EVAL_DATABASE_URL`; trên SQLite không có tìm theo vector.

## Render, Railway, Fly

`render.yaml` và `fly.toml` khai báo API và web. Postgres cần extension `pgvector`. Web là nginx (`frontend/Dockerfile`) chuyển `/` và `/api` tới hostname `honeypot-api:8000`; trên nền tảng không chung mạng Docker, sửa `frontend/nginx.conf` trỏ tới URL nội bộ của API, hoặc mở thẳng `https://<api>/demo`.
