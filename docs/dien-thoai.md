# B chuyển cuộc gọi đang nghe cho Honeypot

A gọi số điện thoại của B. Nếu đường gọi đi qua tổng đài của B, tổng đài giữ kết nối với A trong khi B chuyển sang máy nhánh 700 rồi rời cuộc gọi. H nghe phần tiếp theo, trả lời bằng tiếng Việt và lưu bản chép lời trong phòng phân tích. H không có âm thanh của đoạn A và B đã nói trước khi chuyển.

## Đã có ai làm?

| Nguồn | Đã làm gì | Áp dụng cho Honeypot |
|---|---|---|
| [Lenny, SOUPS 2017](https://www.usenix.org/conference/soups2017/technical-sessions/presentation/sahin) | Sahin, Relieu và Francillon chọn phân tích 200 trong số 487 bản ghi công khai. Bot dùng các câu thu sẵn để giữ hội thoại. | Nhịp ngắt và thời điểm đáp quan trọng. Mẫu đã được công khai có thiên lệch lựa chọn; không suy ra hiệu quả tại Việt Nam. |
| [VitalPBX/Telemarketers-with-Lenny](https://github.com/VitalPBX/Telemarketers-with-Lenny) | Repo có tệp cấu hình máy nhánh Asterisk và thư mục audio. | Dùng ý tưởng máy nhánh mà B chuyển tới. Không dùng giọng thu sẵn của Lenny. |
| [Apate, Australian Government](https://www.aea.gov.au/news/disrupting-scammers-army-ai-bots) | Bot thoại chống lừa đảo đã được đưa ra ngoài phòng thí nghiệm. | Tiền lệ cho H đối thoại qua mạng điện thoại. Không xác lập cách chuyển cuộc gọi trên SIM Việt Nam. |
| [Traister và cộng sự, arXiv 2609.29528](https://arxiv.org/abs/2609.29528) | Preprint báo cáo 10.015 cuộc gọi đến số mồi nhử trong 53 ngày, 6.601 cuộc có ít nhất hai lượt. | Khi đánh giá cần tách cuộc có đối thoại, spam và lừa đảo; đây là dữ liệu số mồi nhử, không phải cuộc B chuyển. |
| [Asterisk AudioSocket](https://docs.asterisk.org/Configuration/Channel-Drivers/AudioSocket/), [giao thức tham khảo](https://github.com/CyCoreSystems/audiosocket), [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Giao thức âm thanh hai chiều và bộ nhận dạng đa ngôn ngữ chạy tại máy. | Asterisk gửi PCM mono 8 kHz; chuyển thành 16 kHz trước khi nhận dạng tiếng Việt. |

## Ba phương án cho B

| Đường gọi | B thao tác thế nào? | Điều kiện |
|---|---|---|
| Số điện thoại công cộng của B được định tuyến qua tổng đài SIP | A gọi số B như bình thường. B nghe, chọn chuyển cuộc hiện tại sang 700 rồi rời. B có thể là máy nhánh hoặc điện thoại di động được tổng đài gọi ra. | Tổng đài phải nằm trong đường thoại từ đầu và giữ nhánh A. Bản này dùng [Asterisk blind transfer](https://docs.asterisk.org/Configuration/Features/Feature-Code-Call-Transfers/). |
| A gọi thẳng vào SIM B | Nếu nhà mạng và máy hỗ trợ chuyển **cuộc đã bắt máy**, B chuyển đến **số công cộng của H**. Nhà mạng của H đưa số đó vào máy nhánh 700. | Cần xác minh dịch vụ chuyển cuộc đang hoạt động trên chính thuê bao B. [VNPT mô tả chuyển khi bận](https://lamdong.vnpt.vn/service/962/2/cac-dich-vu-cong-them); tính năng đó chỉ xử lý cuộc đến khi máy đang bận. Ghép ba bên có thể ngắt cả A và H khi B gác. |
| Hạ tầng thoại đám mây | Số điện thoại hoặc tổng đài của B được kết nối với nhà cung cấp; ứng dụng chuyển nhánh A sang voice agent. | [Twilio ConversationRelay](https://www.twilio.com/docs/voice/conversationrelay/onboarding) xử lý nhận dạng và đọc qua WebSocket. Cần tài khoản, đầu số, kết nối công khai, kiểm tra hỗ trợ vùng và chi phí. Không tự giành được cuộc đang chạy trên SIM ngoài hệ thống. |

## Chạy trên tổng đài thử

1. Dùng Asterisk 22 có app_audiosocket, res_audiosocket, func_uuid, âm báo chuyển máy và chức năng blind transfer. Worker và Asterisk chạy trên cùng máy, cùng không gian mạng. Cổng TCP 9092 chỉ nghe loopback; AudioSocket không xác thực máy khách. Dùng máy tổng đài đáng tin cậy.
2. Khởi tạo API với DB dự án và đặt ADMIN_TOKEN. Chạy **API cùng phiên bản mã này** để áp dụng quy tắc giữ bản chép lời riêng. Chuẩn bị espeak-ng có giọng vi và ffmpeg trong PATH. Từ gốc repo, tạo môi trường Python riêng cho worker và chạy:

   ```sh
   python3 -m venv .local/voice-venv
   .local/voice-venv/bin/python -m pip install -r backend/requirements-voice.txt
   PYTHONPATH=backend .local/voice-venv/bin/python -m scripts.phone_bot --model base
   ```

   Lần đầu cần tải model đa ngôn ngữ; có thể truyền thư mục model cục bộ. Worker dùng DB và cấu hình mô hình văn bản của dự án. Nhận dạng và đọc tiếng chạy tại máy; mô hình văn bản nhận bản chép lời. Quy trình thông thường không lưu file âm thanh.
3. Thêm [cấu hình máy nhánh](../telephony/extensions-honeypot.conf) vào extensions.conf bằng #include. Tạo endpoint PJSIP có xác thực tên honeypot-b cho B, hoặc thay đích của Dial bằng **một số di động B cố định** qua trunk đã cấp quyền. Tránh gọi ngược về chính số đầu vào. Chỉ ánh xạ số thử của B vào honeypot-inbound,s,1. Nếu có số H riêng để thuê bao khác chuyển tới, ánh xạ số H vào honeypot-transfer,700,1.
4. Kiểm tra `features show` trong Asterisk CLI. Khi B đang nghe, bấm mã Blind Transfer của tổng đài, chờ âm báo rồi nhập 700. Ví dụ bản thử đặt `blindxfer = #1` trong [featuremap] của features.conf. Mã này do tổng đài quy định. Chỉ cấp quyền chuyển cho nhánh B (t thường của Dial). Kiểm tra DTMF tới được tổng đài nếu B là điện thoại di động.
5. Người còn lại nghe thông báo, bấm 1 để đồng ý rồi nói sau lời chào. Phím 0 hoặc gác máy kết thúc. H nhận một cuộc tại một thời điểm, tối đa 5 phút sau đồng ý. Bản thử nghe và đáp theo lượt; khi H đang phát tiếng hoặc xử lý, lời chen ngang có thể bị bỏ qua. Bản chép lời không được chuyển sang thư viện cộng đồng.
6. Nghiệm thu thật bằng hai thuê bao thử. A gọi **số của B**, B nói chuyện rồi chuyển máy, xác nhận B rời, A nói một câu mới và nghe H đáp đúng ngữ cảnh. Kiểm tra cả nhánh B không chuyển, A từ chối và A gác máy. Ghi lại loại đường thuê bao và khoảng chờ; kết quả trên tổng đài cục bộ chưa xác nhận nhà mạng hỗ trợ.

Kiểm tra hồi quy tại máy không cần tổng đài: `PYTHONPATH=backend python -m scripts.check_phone` trong môi trường của worker. Dùng SQLite riêng và âm thanh nhân tạo.

## Kết quả thử trên Asterisk 22.5.2

Hai điện thoại được thay bằng hai kênh Local của Asterisk. B nhận cuộc từ A, bấm #1 rồi 700; log cho thấy nhánh B rời cầu nối. Sau đó A bấm 1 và phát mẫu tiếng Việt qua codec μ-law. Worker nhận âm thanh, ghi một lượt vào DB thử riêng và phát PCM về A. Thu đầu ra tại chính nhánh A cho thấy cả hai lượt độc lập đều có tiếng sau khi B rời. Khi A gác máy, hai hội thoại đều chuyển sang ended.

Lượt đầu phát tiếng sau khoảng 20,3 giây tính từ khi phát xong câu thử; agent đáp theo ngữ cảnh. Với ngân sách mô hình 6 giây và tìm kiếm cục bộ, lượt sau khoảng 6,1 giây, dùng câu xin nhắc lại dự phòng. ASR nghe sai một phần cụm “tài khoản ngân hàng”. Hai lần dùng cùng câu tổng hợp không đủ để kết luận độ chính xác, độ trễ điển hình hay chất lượng hội thoại với người thật. Chưa thử trên mạng điện thoại công cộng.

## Thử với hai SIM Viettel cùng máy

Viettel công bố [dịch vụ SIP Trunk](https://shop.viettel.vn/sip-trunk) để nối mạng điện thoại với tổng đài IP và [tài liệu cấu hình Mobile SIP Trunk](https://solution.viettel.vn/getdownloadFileDocument/16/3). Đây là phương án để Asterisk giữ nhánh của A trong lúc gọi SIM 2. Hai SIM di động thông thường chưa cung cấp kết nối này.

Trước khi đăng ký, hỏi nhà cung cấp liệu cá nhân được dùng thử hay không, có đầu số nhận cuộc đến, cho gọi ra di động, cho giữ đồng thời hai nhánh và truyền phím DTMF từ SIM 2 hay không. Xác nhận điều kiện IP tĩnh, cước từng nhánh và chi phí chuyển tiếp từ SIM 1. Nếu không đủ hai nhánh, cuộc gọi đến có thể chiếm hết dung lượng và SIM 2 sẽ không đổ chuông.

Thử bằng cách để A dùng điện thoại khác gọi trực tiếp vào đầu số thử. Chỉ định SIM 2 là đích cố định của Dial. Sau khi B chuyển sang 700 rồi rời, A nói một câu mới và nghe H đáp. Chỉ sau khi cách này hoạt động mới thử cho SIM 1 chuyển đến đầu số tổng đài. Không đặt SIM 2 chuyển ngược về SIM 1.

Trong cấu hình mẫu, đặt `HONEYPOT_SIM2` trong mục `[globals]` của Asterisk trên máy tổng đài (10 chữ số, bắt đầu bằng 0). Khai báo endpoint PJSIP `viettel-out` theo thông số nhà cung cấp, rồi ánh xạ đúng đầu số thử từ trunk đã xác thực vào `honeypot-mobile,s,1`. Nhánh này chỉ quay số cố định do người vận hành cấu hình. Máy nhánh SIP cho B trong cấu hình cũ vẫn dùng `honeypot-inbound,s,1`.
