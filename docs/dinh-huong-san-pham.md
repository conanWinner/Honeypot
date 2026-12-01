# Honeypot: agent được gọi khi người dùng cần hỗ trợ

Honeypot hướng tới một agent chống lừa đảo được người dùng chủ động gọi ra khi nhận tin đáng ngờ. Agent giúp làm rõ ý định và cách dẫn dắt của đối phương. Nếu người dùng đồng ý đóng góp, hệ thống chuyển cuộc thoại thành kịch bản đã ẩn danh, qua kiểm duyệt, rồi phổ biến thành cảnh báo và bài luyện cho cộng đồng.

Trang giới thiệu: `/gioi-thieu`. Web hiện tại là nơi thử agent và phần kiến thức cộng đồng; chưa phải bot đã kết nối Zalo, Telegram hay Facebook.

## Luồng sản phẩm

1. Người dùng gọi bot hoặc chuyển tiếp đoạn tin được chọn. Không mặc định đọc toàn bộ hộp thư.
2. Hiển thị rõ phần hội thoại sẽ tiếp nhận và quyền được cấp. Agent chỉ hoạt động trong phạm vi đó.
3. Bản đầu gợi ý câu trả lời để người dùng duyệt trước khi gửi. Có nút dừng và chuyển về người dùng.
4. Nếu sau này cho phép tự trả lời, dùng persona mồi và phạm vi riêng được chấp thuận; không mặc định mạo danh chính người dùng. Không chuyển tiền, cung cấp OTP thật hoặc cài ứng dụng theo yêu cầu đối phương.
5. Xin đồng ý riêng cho việc đóng góp dữ liệu. Từ chối đóng góp vẫn được dùng chức năng hỗ trợ.
6. Tách dữ liệu gốc khỏi bản dành cho cộng đồng: che danh tính, thông tin cá nhân và chỉ dấu chưa được xác minh; người duyệt xem trước bản sẽ công bố.
7. Cộng đồng đọc dấu hiệu nhận biết, các bước dẫn dụ và cách phản ứng; luyện tập bằng tình huống mô phỏng.

Việc trích xuất và công bố phải chống nội dung bịa đặt, hội thoại bị cắt ngữ cảnh và cố ý đưa số của người vô can vào dữ liệu. Một chỉ dấu xuất hiện không đủ để kết luận cá nhân hay tổ chức là kẻ lừa đảo.

## Thứ tự tích hợp đề xuất

| Kênh | Bản đầu đề xuất | Điều cần xác minh trước khi triển khai |
| --- | --- | --- |
| Web | Demo agent, kiểm tra tin, thư viện, cảnh báo và luyện tập | Đã có; tiếp tục kiểm chứng mô hình và quyền truy cập |
| Telegram | Đã có mã worker nhận tin chuyển tiếp trong chat riêng, allowlist và đồng ý trước khi xử lý; chưa kết nối thật | Cấu hình token và ID người thử, rồi kiểm chứng trực tiếp; nhóm chưa hỗ trợ |
| Zalo | Chọn luồng chính thức mà nền tảng hỗ trợ | Quyền ứng dụng/OA, giới hạn tin nhắn, cơ chế gọi agent; không coi OA đồng nghĩa đọc hộp thư cá nhân |
| Facebook / Messenger | Chọn luồng chính thức cho ứng dụng hoặc Page | Quyền ứng dụng, xét duyệt, phạm vi đọc/gửi; không mặc định bot vào được chat cá nhân |

Không hứa rằng chỉ cần `@Honeypot` là bot vào được mọi cuộc trò chuyện riêng tư. Ưu tiên gọi hỗ trợ trong kênh riêng hoặc chuyển tiếp tin: gắn thẻ bot ngay trước mặt đối phương có thể làm họ dừng nói hoặc đổi chiêu. Cần thử trên tài khoản và quyền thực tế của từng kênh trước khi quyết định cách tích hợp. Adapter Telegram/voice không tự kết nối; worker Telegram là lệnh riêng, xem [hướng dẫn bản thử](telegram-pilot.md).

## Phạm vi hiện tại và phần còn thiếu

Đã có: web, agent đóng vai nạn nhân mồi, phân tích hội thoại, hồ sơ, trích kịch bản qua hàng chờ, cảnh báo và luyện tập.

Đợt cập nhật này thêm trang giới thiệu, khóa API vận hành khi có `ADMIN_TOKEN`, tách bản chưa duyệt khỏi API công khai, giới hạn tra cứu công khai ở dữ liệu đã công bố, bổ sung che dữ liệu luyện tập và bảo vệ CSV. Phiên luyện tập quá 7 ngày được tự xóa lúc khởi động và 6 giờ một lần, để bảng không phình; phiên luyện tập chỉ là bài mô phỏng, không chứa hội thoại gốc của người dùng. Các dữ liệu khác không bị tự xóa. API nhận yêu cầu công khai có giới hạn lượt theo IP và trần lượt gọi LLM mỗi ngày.

Chưa có: kết nối thật các nền tảng, tài khoản người dùng và quyền sở hữu từng hội thoại, giao diện cấp/thu hồi quyền, lựa chọn đóng góp riêng, quy trình ẩn danh hoàn chỉnh trước công bố, giới hạn chi phí theo tài khoản (hiện mới giới hạn theo IP), quy trình xử lý yêu cầu dữ liệu. `ADMIN_TOKEN` chung chỉ phù hợp cho người vận hành bản thử, chưa thay thế đăng nhập và phân quyền nhiều người dùng.

Riêng connector Telegram thử nghiệm đã ràng buộc cuộc thoại theo ID người gửi, có allowlist và `/accept`/`/stop`. Hội thoại của connector chưa được phép trích xuất sang thư viện; phần tài khoản và phân quyền nhiều người dùng trên web vẫn còn thiếu. Bài kiểm tra giả lập: `cd backend && .venv/bin/python -m scripts.check_telegram`.

## Điều kiện để thử với người dùng thật

- Xác minh luồng tích hợp của một kênh trước; đo từ nhận tin tới câu gợi ý trong điều kiện mạng thực.
- Có quyền theo từng người dùng và từng cuộc thoại, không dùng mã quản trị chung cho khách hàng.
- Có thông báo xử lý dữ liệu và lựa chọn đóng góp độc lập trước khi nhận hội thoại thật.
- Có bản xem trước đã ẩn danh và người duyệt trước khi phổ biến; không tự xuất bản nguyên hội thoại.
- Đo khả năng giữ vai, lọt dữ liệu nhạy cảm, cảnh báo sai và chi phí mỗi phiên bằng nhiều cách diễn đạt; không dùng chỉ số mock để khẳng định hiệu quả thực.
- Việc xóa hội thoại và dữ liệu người dùng phải là thao tác riêng được xác nhận đúng phạm vi. Ngoại lệ duy nhất hiện nay là phiên luyện tập quá 7 ngày.

Kiểm tra hồi quy trên dữ liệu riêng: `cd backend && python -m scripts.check_safety`. Script tạo SQLite riêng trong thư mục tạm, dùng mock và giữ lại fixture.

Kiểm tra giao diện: chạy bản preview riêng, rồi `cd frontend && PRODUCT_BASE=http://127.0.0.1:4180 node e2e/product.mjs`. Script chặn mọi request `/api` để dùng dữ liệu giả, kiểm tra desktop/320/390 px, mở khóa, xem bản chờ và tải CSV; ảnh và hồ sơ thử được giữ trong `/tmp/honeypot-product-*`. Có thể đặt `PRODUCT_BROWSER` nếu Chrome nằm ở đường dẫn khác.
