# Pipeline tin nhắn Telegram của Honeypot

A là người gửi tin đáng ngờ, B là người nhận, H là Honeypot. B chọn từng tin muốn đưa cho H.

```mermaid
sequenceDiagram
    participant A as A · Người gửi
    participant B as B · Người nhận
    participant H as H · Honeypot
    A->>B: Gửi tin nhắn
    B->>H: Chuyển tiếp hoặc dán tin trong chat riêng
    H->>H: Kiểm tra tài khoản được phép và trạng thái đồng ý
    alt B đã dùng /accept và tin hợp lệ
        H->>H: Xử lý một lượt và lưu hội thoại riêng
        H-->>B: Gửi câu trả lời gợi ý
        opt B muốn phản hồi
            B->>A: Tự gửi câu đã chọn hoặc chỉnh sửa
        end
    else B chưa đồng ý hoặc đã dùng /stop
        H-->>B: Hướng dẫn dùng /accept
    end
```

Sơ đồ trên giả định B thuộc danh sách thử. Worker bỏ qua tin từ tài khoản ngoài danh sách và nhóm. Một lần đồng ý có hiệu lực cho các tin sau đến khi B dừng. Worker kiểm tra mã sự kiện Telegram để tránh chạy lại mô hình cho một lượt đã xử lý.

```mermaid
flowchart TD
    I["Tin B chọn + trạng thái hội thoại"] --> R["Kiểm tra đầu vào, cập nhật manh mối và tìm tối đa 6 kịch bản đã xuất bản"]
    R --> A["Phân tích ý định, dấu hiệu và giai đoạn"]
    R --> P["Lập kế hoạch cho lượt trả lời"]
    A --> G["Chọn mục tiêu dựa trên kết quả có sẵn và lịch sử"]
    P --> G
    G --> V["Viết câu nháp theo nhân vật giả lập"]
    V --> S["Kiểm tra bằng luật; gọi mô hình an toàn khi cần"]
    S --> F["Chốt câu trả lời, sửa hoặc dùng câu dự phòng"]
    F --> D["Lưu hai phía của lượt thoại và cập nhật trạng thái"]
    D --> B["Đưa gợi ý vào hàng chờ gửi riêng cho B"]
```

Các ô phân tích, lập kế hoạch và viết nháp là vai trò trong cùng bộ điều phối. Bộ điều phối có giới hạn thời gian và có thể dùng kết quả dự phòng khi mô hình chậm. Thư viện cộng đồng là nguồn tra cứu đầu vào; bản thử Telegram chặn trích xuất hội thoại riêng sang thư viện.

Mã nguồn: [worker Telegram](../backend/scripts/telegram_bot.py), [điều phối một lượt](../backend/app/agent/orchestrator.py), [quy tắc trích xuất](../backend/app/services/library.py).
