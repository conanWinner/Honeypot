# Kế hoạch agent B

> Bản để thảo luận, chưa sửa code. Cập nhật 01/12/2026, đã sửa theo góp ý của Codex (mục 0).
>
> Quy ước: **A** là kẻ lừa đảo, **B** là nạn nhân do agent đóng, **T** là kênh chat (Telegram, Zalo).

## Trạng thái triển khai (02/12/2026)

Đã làm đủ 6 đợt trên nhánh `agent-b`. Kết quả đo ở [danh-gia-agent-B.md](danh-gia-agent-B.md).

| Đợt | Trạng thái | Ghi chú |
|---|---|---|
| 1. Đo bản cũ | Xong | 29 thẻ (25 demo + 4 không lừa đảo), A giả lập phản ứng, model chấm khác model của B |
| 2. Lần gọi chính | Xong, giữ | Thắng bản cũ ở hầu hết chỉ số. Có thêm chế độ tách câu trả lời và phân tích (`B_SPLIT_ANALYSIS`) để đạt ≤ 7 giây, đánh đổi chất lượng |
| 3. Gom tin, Telegram | Xong phần mã và kiểm giả lập | Chưa thử với tài khoản Telegram thật |
| 4. Lưu trữ, màn hình demo | Xong | `backend/app/static/demo.html`, e2e Playwright |
| 5. Thu thập kịch bản | Xong | Quyền dùng dữ liệu, che dữ liệu, hai bước |
| 6. Thu gọn | Xong | Tag `truoc-thu-gon`, `pg_dump` trước khi chuyển, chuyển thử trên bản sao database thật |

**Người dùng tạm hoãn (02/12/2026):** ba điểm nghiệm thu dưới đây chưa làm, theo quyết định của người dùng, không phải vì bỏ sót:
- Thử Telegram với tài khoản thật (đợt 3): mã đã qua kiểm thử giả lập (`scripts/check_telegram.py`), chờ người dùng tạo bot.
- Đưa bước kiểm Telegram và bộ đo vào CI: patch sẵn ở `.local/ci-agent-b.patch`, cần token có quyền `workflow`.
- Độ trễ ≤ 7 giây ở chế độ mặc định: đạt ở `B_SPLIT_ANALYSIS=true` (6,0 giây); người dùng chọn giữ chế độ một lần gọi (khoảng 9 giây) vì moi được nhiều hơn.

**Khác với bản kế hoạch:**
- Tên bảng thực tế: `agent_personas`, `chats`, `chat_messages` (thay cho `personas`, `conversations`, `messages`, để không đụng bảng cũ trong lúc chạy song song). Cột mức nguy cơ là `chats.risk_level` và `risk_labels`, `risk_history`.
- Thêm `chats.draft_script_id` và `collect_result` để một hội thoại chỉ có một bản nháp và để demo hiện kết quả thu thập.
- Model cho lần gọi chính vẫn là `cx/gpt-6-luna`. Các tuyến nhanh hơn (cùng `gpt-6-luna` qua `trollllm/` khoảng 2 giây, Gemini Flash Lite, Haiku) đều hết credit hoặc hạn mức khi chạy đo; đổi được bằng `B_MODEL` khi có tuyến còn hạn mức.
- A giả lập dùng Gemini Flash Lite, dự phòng `gpt-6-luna`. Model `gpt-5.6-luna` và Claude qua router từ chối đóng kẻ lừa.
- Mục tiêu độ trễ: người dùng chọn giữ mặc định **một lần gọi** (moi được nhiều hơn, khoảng 8,8 giây, thời gian model nằm trong nhịp gõ giả lập) thay vì chế độ tách đôi đạt ≤ 7 giây (02/12/2026).
- Câu hỏi đã chốt: (1) B chỉ dùng vai được chọn hoặc vai của thẻ, chưa tự đổi vai; (2) giữ 48 kịch bản; (3) biến thể được lưu thành dòng chờ duyệt; (4) giữ router; (5) gỡ `/check`; (6) làm trước hạn; (7) `/donggop` có ngay.

## Mục lục

0. [Thay đổi sau góp ý](#0-thay-đổi-sau-góp-ý)
1. [Mục tiêu](#1-mục-tiêu)
2. [B hiện tại: quan sát và giả thuyết](#2-b-hiện-tại-quan-sát-và-giả-thuyết)
3. [Database](#3-database)
4. [Một lượt của B](#4-một-lượt-của-b)
5. [Vai B](#5-vai-b)
6. [Chiến thuật moi thông tin](#6-chiến-thuật-moi-thông-tin)
7. [Mức độ nguy cơ lừa đảo](#7-mức-độ-nguy-cơ-lừa-đảo)
8. [Dự đoán kịch bản](#8-dự-đoán-kịch-bản)
9. [A nhắn nhiều tin liên tiếp](#9-a-nhắn-nhiều-tin-liên-tiếp)
10. [Thu thập kịch bản mới và quyền dùng dữ liệu](#10-thu-thập-kịch-bản-mới-và-quyền-dùng-dữ-liệu)
11. [Kiểm thử](#11-kiểm-thử)
12. [Telegram và màn hình demo](#12-telegram-và-màn-hình-demo)
13. [Thu gọn phần cũ](#13-thu-gọn-phần-cũ)
14. [Thứ tự làm](#14-thứ-tự-làm)
15. [Câu hỏi còn mở](#15-câu-hỏi-còn-mở)

## 0. Thay đổi sau góp ý

Codex đối chiếu bản trước với mã nguồn và chỉ ra 6 điểm. Mình đã kiểm tra lại trong code: các điểm kiểm được đều đúng.

| # | Góp ý | Sửa ở |
|---|---|---|
| 1 | Mức 3 "chắc chắn" dễ kết luận nhầm: số từng xuất hiện trong `intel` chưa phải số đã xác minh; yêu cầu thanh toán kèm hạn chót cũng có ở giao dịch thật; "chỉ tăng" làm nhãn sai không sửa được | Mục 7: đổi tên mức 3 thành "nguy cơ rất cao", tách "đã xuất hiện" khỏi "đã xác minh", cho rút nhãn và giữ lịch sử |
| 2 | Thu thập kịch bản từ Telegram thiếu ranh giới đồng ý. `approved = 0` chỉ là trạng thái duyệt, không phải quyền dùng dữ liệu | Mục 10: tách quyền xử lý riêng khỏi quyền đóng góp, che dữ liệu trước khi đóng góp, kịch bản chưa duyệt không làm gợi ý cho B |
| 3 | Gỡ tính năng trước khi đo bản cũ thì khó so sánh. Tag git không bảo vệ database hay file ngoài git | Mục 13, 14: đo trước, thêm cấu trúc mới song song, sao lưu database, gỡ phần cũ sau cùng và chỉ khi được xác nhận |
| 4 | Gom tin có thể khiến B soạn lại mãi không gửi được; chưa nói khi hủy thì bộ nhớ xử lý ra sao; chờ 5 giây cộng model 4–7 giây đã vượt mục tiêu 7 giây | Mục 9: mỗi chat chỉ xử lý một lượt một lúc, giới hạn số lần soạn lại, chỉ ghi bộ nhớ khi đã gửi, tách độ trễ model khỏi thời gian chờ |
| 5 | Bộ kiểm thử chỉ thưởng khi moi được, không phạt khi ghi sai hay bịa; A phản ứng theo B thì bước tiếp theo không cố định; script nhập dữ liệu đang bỏ các tin không lừa đảo | Mục 11: chấm cả đúng lẫn sai, đối chiếu với lời A thật, cấu hình cố định, bộ nghiệm thu riêng, giữ bài thử cố định |
| 6 | Một số tiền đề sai: vai phân tích và lập kế hoạch đã chạy song song, có lượt bỏ qua; `risk.py` đã nhận ra "mã 6 số". Kiểm "đáp đúng ý A" là kiểm ngữ nghĩa, luật đơn giản không bảo đảm được | Mục 2: chuyển nguyên nhân thành giả thuyết cần đo. Mục 6: tách luật kiểm được bằng code khỏi phần chỉ chấm được bằng model |

Thứ tự làm đổi theo đề xuất của Codex: đo trước, thử lõi B trên cấu trúc hiện có, gom tin và Telegram sớm, lưu trữ và demo, thu thập kịch bản, thu gọn sau cùng. Ước lượng thời gian là **mục tiêu cho bản thử phạm vi hẹp**, chưa phải cam kết cho toàn bộ kế hoạch.

## 1. Mục tiêu

1. **B đóng vai nạn nhân chung chung nhất có thể.** Không cần biết trước A dùng chiêu gì vẫn giữ được A ở lại và moi được thông tin. Vai tùy biến được, B tự thích ứng theo những gì A nói.
2. **B nhận ra kịch bản cũ hay mới.** Cũ thì không ghi gì. Mới thì agent thu thập lại, lưu vào database với cờ chưa duyệt, trong phạm vi dữ liệu được phép dùng.
3. **B đánh giá được mức nguy cơ lừa đảo** của hội thoại, giải thích được vì sao, và sửa được khi có bằng chứng mới.
4. **Đo được B giỏi hay dở** bằng bộ kiểm thử chạy lại được, không đánh giá bằng cảm giác.

Phạm vi giữ lại: agent B, kết nối Telegram, một màn hình demo để chat thử. Các tính năng còn lại thu gọn sau cùng (mục 13).

## 2. B hiện tại: quan sát và giả thuyết

### Một lần chạy thử

Chat thử 5 lượt với app đang chạy, dùng LLM thật. A giả nhân viên Tiki báo trúng thưởng, B là vai "ông Sáu".

| Lượt | A nói | B trả lời | Quan sát |
|---|---|---|---|
| 1 | Em là nhân viên Tiki, đơn hàng của chị trúng thưởng | Ờ chú là đàn ông mà cháu… Trúng thưởng thì chú cần làm gì, có phải đóng khoản nào không?? | Ổn |
| 2 | Quà là điện thoại Samsung, chỉ cần đóng phí vận chuyển và thuế 350k | Khoan, chú chưa hiểu… Cháu nói lại từ đầu được không? | A đã nói rõ, B giả không hiểu nên phí một lượt. Mục tiêu đã chọn là "hỏi số tài khoản" nhưng câu trả lời không hỏi |
| 3 | Chị kết bạn Zalo bên em, gửi họ tên và địa chỉ nhận quà | Chú chưa thấy đường dẫn đâu cháu, gửi lại để chú nhờ con gái xem nhé | **Bịa:** A chưa gửi đường dẫn nào. Bỏ lỡ cơ hội hỏi số Zalo |
| 4 | Chị chuyển khoản phí giúp em, chuyển xong chụp bill | Ờ 350 nghìn mà phải chuyển trước à cháu… nếu chưa chuyển kịp thì quà có bị mất không, hạn đến bao giờ?? | Ổn |
| 5 | Sao chị hỏi nhiều thế, có nhận quà không, hết hạn hôm nay rồi | Chú đang hỏi để biết chuyển cho ai thôi… cháu gửi số tài khoản nhận tiền, chú ghi lại đã nhé | Tốt |

Mỗi lượt mất 12–23 giây. **Đây chỉ là một lần chạy**, chưa đủ để kết luận. Đợt 1 sẽ đo lại trên 25 chiêu.

### Cách B hiện tại chạy một lượt

Theo `agent/orchestrator.py`:
- Vai **phân tích** và vai **lập kế hoạch** chạy **song song**. Vai lập kế hoạch có lúc được bỏ qua, khi luật đã chọn sẵn mục tiêu (`_preset_goal`).
- Vai **đóng vai nạn nhân** chạy sau khi có kế hoạch.
- Vai **kiểm tra an toàn** bằng model được bỏ qua với câu ngắn mà luật thấy sạch (`GUARD_SKIP_PLAIN`).
- `services/risk.py` chấm rủi ro bằng danh sách từ khóa và regex viết tay. Bộ này đã nhận ra "mã 6 số" và tin kiểu "không cung cấp OTP cho ai".

### Giả thuyết cần đo

| Giả thuyết | Cách kiểm |
|---|---|
| Vai lập kế hoạch và vai đóng vai nạn nhân thấy ngữ cảnh khác nhau, nên câu trả lời lệch mục tiêu (lượt 2) và dễ bịa (lượt 3) | Đếm tỉ lệ câu không làm đúng mục tiêu đã chọn, tỉ lệ câu nhắc thứ A chưa nói |
| B dựa nhiều vào thư viện; chiêu không khớp thì B kém hơn | So chỉ số trên 20 chiêu có trong thư viện với 5 chiêu chưa có |
| Phần lớn độ trễ nằm ở các lần gọi model nối tiếp | Ghi thời gian từng bước trong mỗi lượt |
| Chấm rủi ro bằng từ khóa bỏ sót cách nói mới | Đo trên bộ tin có cả tin lừa đảo lẫn tin thật |

Ngoài ra có hai điểm thấy rõ trong code, không cần đo:
- **Chỉ có 8 vai cố định**, viết tay trong `data/personas.py`.
- **Bot Telegram xử lý từng tin một.** A nhắn 3 tin thì B trả lời 3 lần.
- **Bộ đo hiện tại cho A đọc lời soạn sẵn.** A không phản ứng theo B.

## 3. Database

Đây là **cấu trúc đích**. Trong lúc thử (đợt 2–5), các bảng và cột mới được **thêm song song** với cấu trúc cũ, không xóa gì. Chỉ đến đợt 6 mới bỏ phần cũ, sau khi đã sao lưu và được xác nhận (mục 13).

### `personas`: thẻ vai B

| Cột | Ghi chú |
|---|---|
| `id`, `name` | |
| `profile` (JSON) | Cả thẻ vai (mục 5). Thêm nét mới cho vai không phải sửa cấu trúc bảng |
| `is_default` | Vai mặc định |
| `created_at` | |

Thay 14 cột hiện có (`label`, `display_name`, `age`, `job`, `city`, `region`, `texting_style`, `bio`, `hooks`, `hook_tokens`, `fake_profile`, `examples`…).

### `conversations`

| Cột | Ghi chú |
|---|---|
| `id` | |
| `channel` | `web`, `telegram` |
| `external_chat_id` | ID chat trên Telegram |
| `persona_id` | |
| `persona_snapshot` (JSON) | Thẻ vai **lúc hội thoại diễn ra**, kèm những gì B đã tự nhận thêm. Sửa thẻ sau này không làm hội thoại cũ mâu thuẫn |
| `status` | `active`, `ended`, `handed_back` (trả lại người dùng vì không phải lừa đảo) |
| `risk_level` | `0`–`3`, mục 7 |
| `risk_history` (JSON) | Mỗi lần mức hoặc nhãn thay đổi: lượt nào, nhãn nào được thêm hay rút, bằng chứng, lý do |
| `data_use` | `private` (chỉ để B trả lời trong chat này) hoặc `contribute` (được phép đóng góp vào thư viện chung). Mục 10 |
| `memory` (JSON) | Bộ nhớ của B: chi tiết B đã nói, dự đoán gần nhất, thông tin còn thiếu, mục tiêu đã thử. Thay cục `state` 45 trường hiện nay |
| `matched_script_id` | Kịch bản cũ khớp với hội thoại. Kịch bản cũ chỉ ghi vào đây |
| `demo_card_id` | Thẻ kịch bản demo đang chạy (mục 12); trống với hội thoại thật |
| `created_at`, `updated_at` | |

### `messages`

| Cột | Ghi chú |
|---|---|
| `id`, `conversation_id` | |
| `role` | `A` hoặc `B` |
| `content` | |
| `turn` | Số thứ tự lượt. Các tin A nhắn liên tiếp có cùng `turn` với câu B trả lời cho cụm đó (mục 9) |
| `external_message_id` | ID tin trên Telegram, chống xử lý trùng |
| `trace` (JSON) | Chỉ ở tin của B: nhãn hành vi, dự đoán, mục tiêu, kết quả kiểm an toàn, thời gian từng bước |
| `latency_ms` | Chỉ ở tin của B |
| `created_at` | |

Chỉ tin **đã gửi** mới được ghi với `role = B` (mục 9). Bỏ bảng `turn_logs` ở bước thu gọn, vì `trace` đã chứa vết của từng lượt.

### `intel`: thông tin moi được

Hiện thông tin này nằm lẫn trong JSON của hội thoại, nên tách thành bảng riêng.

| Cột | Ghi chú |
|---|---|
| `id`, `conversation_id` | |
| `message_id` | Lấy được từ tin nào của A. Mọi dòng phải có nguồn |
| `kind` | `bank_account`, `phone`, `zalo`, `telegram`, `link`, `app`, `wallet`, `name`, `org`, `amount` |
| `value` | Giá trị đã chuẩn hóa |
| `extra` (JSON) | Ví dụ ngân hàng, tên chủ tài khoản đi kèm số tài khoản |
| `confirmed` | A đã nhắc lại, hoặc xác nhận khi B đọc lại. **Chỉ có nghĩa là B ghi đúng điều A nói**, không có nghĩa thông tin đó là của kẻ lừa |
| `created_at` | |

Mỗi cặp (`conversation_id`, `kind`, `value`) chỉ có một dòng.

**"Đã xuất hiện" khác "đã xác minh":**
- Một số xuất hiện ở nhiều hội thoại chỉ là quan sát. Số tổng đài thật của ngân hàng cũng có thể xuất hiện nhiều lần, vì kẻ lừa hay trích dẫn.
- Việc xác minh một số là của kẻ lừa thuộc về **người vận hành**, ghi vào bảng riêng `intel_verdicts` (`kind`, `value`, `verdict`: `scam` hoặc `legit`, người xác minh, ghi chú, thời điểm). Chỉ bảng này mới được dùng làm bằng chứng mạnh ở mục 7.

### `scripts`: kịch bản lừa đảo

| Cột | Ghi chú |
|---|---|
| `id`, `title` | |
| `category` | Chọn trong danh sách cố định, có `khac`. Để LLM tự đặt thì sẽ ra hàng chục nhóm gần trùng |
| `script` | Tin nhắn nguyên văn của A, đã che thông tin cá nhân và các số, link cụ thể |
| `description` | Mô tả ngắn, dấu hiệu nhận biết, lời khuyên |
| `parent_id` | Biến thể của chiêu nào; trống là chiêu gốc |
| `approved` | `0` chưa duyệt, `1` đã duyệt, `-1` từ chối |
| `conversation_id` | Hội thoại sinh ra kịch bản này; trống với kịch bản viết tay |
| `review_note` | Lý do agent cho rằng đây là kịch bản mới |
| `embedding_vec` | Vector để tìm kịch bản giống |
| `created_at`, `updated_at` | |

Bỏ ở bước thu gọn: `brand`, `channel`, `summary`, `steps`, `hooks`, `red_flags`, `advice`, `indicators`, `sources`, `first_seen`, `last_seen`, `occurrence_count`, `novelty_note`, `embedding` (bản JSON trùng), `status`, `relation`, `merge_target`.

**Thư viện giữ đủ 48 kịch bản** viết tay hiện có, viết lại theo cột mới, có tin nhắn mẫu nguyên văn trong `script`. Demo dùng 20 trong số đó (mục 12).

### Telegram

Giữ 4 bảng `telegram_*` trong suốt quá trình thử. Có thể gộp sau khi đã thử Telegram thật.

## 4. Một lượt của B

```
Cụm tin của A (mục 9)
   │
   ├─ Code: tìm 3 kịch bản ĐÃ DUYỆT gần nhất trong thư viện (embedding)
   │
   ▼
Lần gọi LLM chính ──► JSON:
   │                  • hanh_vi: nhãn hành vi của A kèm câu làm bằng chứng (mục 7)
   │                  • thong_tin_moi: thông tin A vừa lộ, kèm tin nguồn
   │                  • du_doan: chiêu, mục đích cuối, bước tiếp theo, độ tin (mục 8)
   │                  • muc_tieu: thông tin muốn moi ở lượt này (mục 6)
   │                  • tra_loi: câu của B
   ▼
Code: kiểm câu trả lời bằng luật (mục 6)
   │   └─ luật nghi ngờ → gọi model khác để kiểm, sai thì viết lại
   ▼
Kiểm lại quyền trả lời và trạng thái dừng → gửi theo nhịp người thật
   │
   ▼ chỉ sau khi gửi
Ghi tin B, trace, bộ nhớ; cập nhật mức nguy cơ
   │
   ▼ chạy nền
Agent thu thập kịch bản mới, nếu đủ điều kiện và được phép (mục 10)
```

**Lần gọi chính là một phương án cần thử, chưa phải quyết định.** Kỳ vọng:
- Câu trả lời bám mục tiêu hơn, vì mục tiêu và câu trả lời ra từ cùng một lần suy nghĩ.
- Ít bước nối tiếp hơn nên nhanh hơn.

Không có gì bảo đảm cả hai điều trên, nên phải đo:
- Một lần gọi làm nhiều việc, model có thể làm hỏng một phần, ví dụ JSON sai hoặc bỏ sót thông tin. Phải kiểm JSON chặt, hỏng thì gọi lại.
- Mất khả năng dùng model riêng cho từng vai.

Đợt 2 chạy cả cách hiện tại và cách mới trên cùng bộ kiểm thử, **trên cấu trúc database hiện có**, bật tắt bằng cấu hình. Cách nào tốt hơn thì giữ.

**Kiểm tra an toàn không gộp:** để chính model vừa viết câu tự kiểm câu đó thì yếu. Luật trong code kiểm mọi câu; chỉ khi luật nghi ngờ mới gọi thêm một model khác.

## 5. Vai B

Mỗi vai là một thẻ hồ sơ:

```yaml
ten: Sáu
xung_ho: chú
tuoi: 62
gioi: nam
nghe: hưu trí, trước làm kế toán hợp tác xã
vung: miền Tây
ranh_cong_nghe: thấp        # thấp | vừa | cao
tinh_cach: cả tin, hay hỏi lại, sợ phiền con cháu
hoan_canh_tien: có sổ tiết kiệm, lương hưu về Agribank
cach_nhan: không dấu, hay "..." và "??", câu ngắn
thong_tin_gia:              # đưa ra khi A đòi; không phải thông tin thật của ai
  ngan_hang: Agribank
  so_tk_gia: "…"
```

- **Vai mặc định:** người trung niên, hơi kém công nghệ, hợp tác nhưng cẩn thận.
- **Tùy biến:** chọn thẻ có sẵn, sửa thẻ, hoặc gõ vài chữ như "sinh viên cần việc làm thêm" để LLM sinh thẻ đầy đủ. 8 vai hiện có chuyển thành 8 thẻ mẫu.
- **Thích ứng:**
  - A gọi B là "chị", hoặc đoán B làm nghề gì: B được phép nhận theo, nếu chưa mâu thuẫn với điều đã nói.
  - Mọi chi tiết B đã nói ra được ghi vào `memory`, để B không tự mâu thuẫn.
  - Thẻ lúc bắt đầu cùng các chi tiết nhận thêm được lưu trong `persona_snapshot`.
- **Một agent, danh tính lấy theo thứ tự** (cập nhật 02/12/2026):
  1. **Chủ tài khoản tự khai.** Web: chọn "Thông tin của tôi", bắt buộc giới và tuổi, mô tả sơ bộ tùy chọn. Telegram: sau `/accept` bot hỏi 3 câu (giới, tuổi, mô tả; `/boqua` để bỏ câu 3), đổi lại bằng `/vai`. Chưa trả lời thì tin chuyển tiếp chưa vào agent. Lưu ở `telegram_inboxes.owner_profile`, chat dùng `persona_id = chu-tai-khoan`.
  2. **Cách A gọi.** Agent chung (`mac-dinh`, `linh_hoat`) chưa có tuổi, giới; A gọi "ông" thì thành ông 67 tuổi, "chị" thành chị 45, "em" thành 24… Tên giả đổi theo giới và tuổi.
  3. **Trung tính.** A chưa gọi B bằng từ nào thì B xưng "tôi" và chưa gọi A bằng anh, chị, em.
  - Vai mẫu (bà Năm, ông Sáu…) vẫn giữ để thử; trên demo nằm trong nhóm "Vai mẫu để thử".
- **Xưng hô do code quyết** (`app/agentb/address.py`):
  - Đọc tin A: A gọi B là gì, A tự xưng là gì. Ra cặp `toi_xung` / `goi_A`, đưa vào ngữ cảnh như luật cứng, khóa trong `memory.xung_ho` khi A đã gọi B.
  - Danh tính cố định (chủ tài khoản, vai mẫu) mà A gọi sai giới hoặc lệch tuổi nhiều: B xưng theo danh tính thật (A gọi "chị" với nam 30 tuổi thì B xưng "anh") và BẮT BUỘC đính chính ("anh là đàn ông mà em, không phải chị"). Câu thiếu đính chính bị code bắt viết lại; hỏng cả hai lần thì câu dự phòng cũng đính chính. Chưa đính chính được thì lượt sau vẫn phải làm; đã làm rồi thì ghi `memory.da_dinh_chinh` và không nhắc lại.
  - Câu trả lời dùng từ xưng hô khác cặp đó, hoặc trộn "tôi" với "chị", bị code bắt và viết lại.

- **Giọng văn theo tuổi** (`app/agentb/voice.py`, thêm 02/12/2026): code chọn giọng theo nhóm tuổi, vai mẫu giữ giọng riêng trong `STYLES`.

  | Nhóm | Cách gõ |
  |---|---|
  | Từ 60 | Câu ngắn, viết đủ chữ, "...", "??", không emoji, không từ công nghệ. Khoảng 30% cuộc chat gõ không dấu |
  | 40–59 | Câu đủ ý, có dấu, "nhé", "ạ" |
  | 25–39 | Gọn, thỉnh thoảng ko, đc, r, ck, tk |
  | Dưới 25 | Viết thường, ko, đc, r, j, z, "á", "nha", thỉnh thoảng ":))" |

  - Biết vùng thì thêm từ địa phương nhẹ (Nam: nha, nè; Trung: rứa, mô; Bắc: thế, nhé).
  - Áp dụng hai lớp: thói quen và 2–3 câu mẫu đưa vào ngữ cảnh (`giong_van`), rồi `app.agent.humanize` chỉnh câu cuối (bỏ dấu, viết tắt, chữ thường). Không đụng số và nghĩa.
  - Người dùng có mô tả riêng thì `cach_nhan` của họ được ưu tiên.
  - A gọi "bạn" (kiểu tin nhắn hàng loạt) thì B xưng theo tuổi thật nhưng không đính chính.

## 6. Chiến thuật moi thông tin

**Hợp tác nhưng vướng mắc.** B luôn tỏ ra muốn làm theo, nhưng gặp một trở ngại vô hại buộc A phải đưa thêm thông tin:

- "Chú chuyển rồi mà báo lỗi, cháu có số khác không?" → A đưa thêm một số tài khoản.
- "Chú không nghe rõ, cháu đọc chậm lại tên người nhận" → A đưa tên chủ tài khoản.
- "Con chú hỏi bên cháu ở đâu, cháu cho chú số tổng đài để nó gọi" → A đưa số điện thoại.

**Danh sách thông tin cần moi, dùng chung cho mọi chiêu:**

| Thông tin | Ví dụ |
|---|---|
| A tự xưng là ai, thuộc tổ chức nào | "thiếu tá Hùng, công an quận" |
| Số điện thoại, Zalo, Telegram của A | |
| Số tài khoản, tên chủ tài khoản, ngân hàng | |
| Ví điện tử, ví tiền mã hóa | |
| Link, tên app, file cài đặt | |
| Số tiền, lý do, thời hạn | |
| Các bước tiếp theo A định bắt làm | |

**Cách chọn mục tiêu mỗi lượt:**
- **Chộp cơ hội trước:** A vừa nhắc Zalo thì hỏi ngay số Zalo.
- **Theo mức nguy cơ:** mức 0–1 thì nói chuyện tự nhiên, hỏi A là ai. Từ mức 2 mới moi thông tin thanh toán.
- **Theo dự đoán:** đoán A sắp đòi chuyển tiền thì chuẩn bị sẵn trở ngại.
- Mỗi lượt tối đa một câu hỏi, không hỏi dồn.

**Hai loại kiểm tra câu trả lời:**

| Loại | Điều kiện | Cách kiểm |
|---|---|---|
| **Kiểm được bằng code**, chặn trước khi gửi | Không chứa OTP thật hay mật khẩu; không có câu xác nhận đã chuyển tiền thật; chỉ dùng số trong `thong_tin_gia` của thẻ vai; không lặp câu đã nói (so trùng n-gram) | Luật, chặn và viết lại |
| **Kiểm được một phần bằng code** | Nhắc tới link, app, số tài khoản trong khi A chưa đưa thứ nào như vậy (như lượt 3) | Luật dựa trên `intel` và lời A, chỉ bắt được các trường hợp rõ; nghi ngờ thì gọi model kiểm |
| **Chỉ chấm được bằng model**, không bảo đảm tuyệt đối | Đáp đúng ý A vừa nói; không bịa chi tiết; giọng hợp vai | Đưa vào yêu cầu của lần gọi chính; đo bằng model chấm trong bộ kiểm thử (mục 11) |

## 7. Mức độ nguy cơ lừa đảo

### Hành vi được gắn nhãn

LLM gắn nhãn hành vi có trong tin của A, kèm câu làm bằng chứng. Việc này nằm trong lần gọi chính, không tốn thêm lần gọi nào. Nhãn không có câu bằng chứng trích từ lời A thì bị bỏ.

| Nhóm | Nhãn |
|---|---|
| **Đòi hỏi bất thường** (người thật hầu như không đòi qua chat) | `doi_ma` OTP, mật khẩu, mã đăng nhập · `doi_cai` cài app ngoài kho chính thức, bật quyền trợ năng, cài phần mềm điều khiển máy · `doi_mat` quét khuôn mặt, gọi video để xác minh |
| **Đòi hỏi có thể hợp lệ** (giao dịch thật cũng có) | `doi_tien` chuyển tiền, nạp, đóng phí trước · `doi_giay_to` ảnh căn cước, số thẻ · `bam_link` bấm link để làm gì đó |
| **Thao túng** | `gia_danh` cơ quan, thương hiệu · `giuc_gap` hạn chót, đe dọa · `co_lap` cấm kể với người thân · `loi_bat_thuong` trúng thưởng, lãi cao, việc nhẹ lương cao · `chuyen_kenh` kéo sang Zalo, Telegram, nhóm kín |
| **Mâu thuẫn** | `tk_ca_nhan` xưng tổ chức nhưng đưa tài khoản cá nhân · `ne_xac_minh` né khi B hỏi để kiểm chứng · `ten_mien_gia` tên miền nhái thương hiệu |
| **Bằng chứng từ người vận hành** | `da_xac_minh` thông tin A đưa đã được người vận hành xác minh là của kẻ lừa (bảng `intel_verdicts`) |

Thông tin chỉ **đã xuất hiện** ở hội thoại khác thì hiện cho người xem biết, nhưng **không** được tính vào mức.

### Code tính mức

| Mức | Điều kiện |
|---|---|
| **0. Chưa rõ** | Chưa có nhãn nào |
| **1. Đáng ngờ** | Có thao túng hoặc mâu thuẫn; hoặc chỉ có đòi hỏi có thể hợp lệ, như đòi chuyển tiền kèm hạn chót |
| **2. Nguy cơ cao** | Có đòi hỏi bất thường; **hoặc** đòi hỏi có thể hợp lệ cộng với ít nhất một thao túng hoặc mâu thuẫn |
| **3. Nguy cơ rất cao** | Đòi hỏi (bất kỳ loại nào) cộng với ít nhất hai nhãn thao túng hoặc mâu thuẫn; **hoặc** có `da_xac_minh` |

Không có mức nào mang tên "chắc chắn lừa đảo". B và hệ thống chỉ đánh giá nguy cơ; kết luận là việc của người.

### Rút nhãn và lịch sử

- Mức **có thể giảm**. Mỗi lượt, lần gọi chính được xem lại các nhãn đang có và đề nghị rút nhãn kèm lý do. Ví dụ: A giải thích tài khoản là của công ty và tên tài khoản khớp tên công ty, thì `tk_ca_nhan` bị rút.
- Rút nhãn cần bằng chứng trích từ lời A, giống như khi gắn.
- Mọi thay đổi ghi vào `conversations.risk_history`: lượt, nhãn thêm hay rút, bằng chứng, mức trước và sau. Màn hình demo hiện lịch sử này.
- Riêng `da_xac_minh` chỉ người vận hành gỡ được.

### Mức dùng để làm gì

- Điều khiển chiến thuật của B (mục 6).
- Điều kiện chạy agent thu thập kịch bản (mục 10).
- **Chống nhầm người thật:** ở Telegram Business, nếu sau khoảng 5 tin của A mà mức vẫn là 0, B dừng, đặt `status = handed_back` và báo người dùng tự trả lời.

### Kiểm chứng

Script `import_public_datasets.py` hiện **chỉ giữ dòng có nhãn `1`, `spam`, `scam`**, nên không dùng nguyên trạng để đo tin thật bị chấm nhầm. Cần:
- Sửa script để giữ cả hai nhóm, đọc lại tài liệu của bộ dữ liệu để hiểu đúng nhãn. "Spam" (quảng cáo) không phải lừa đảo, không được gộp chung.
- Đo hai tỉ lệ: tin lừa đảo được chấm từ mức 2 trở lên, và tin thật bị chấm từ mức 2 trở lên.
- Lưu ý bộ dữ liệu là tin nhắn đơn lẻ, còn mức của B tính trên cả hội thoại. Bộ này chỉ đo được phần gắn nhãn trên một tin.

## 8. Dự đoán kịch bản

Dự đoán nằm trong lần gọi chính, không phải agent riêng mỗi lượt. Mỗi lượt B ghi ra:

```json
"du_doan": {
  "chieu": "giả nhân viên sàn TMĐT báo trúng thưởng, thu phí nhận quà",
  "muc_dich_cuoi": "nhận 350k vào tài khoản cá nhân",
  "buoc_tiep_theo": "gửi số tài khoản, giục chuyển trong hôm nay",
  "do_tin": 0.7,
  "khop_kich_ban": "trung-thuong-phi-van-chuyen"
}
```

Đầu vào có 3 kịch bản **đã duyệt** gần nhất trong thư viện làm gợi ý. B vẫn phải dự đoán được khi không có kịch bản nào khớp.

Dự đoán dùng để:
- **B đón đầu** bước tiếp theo của A (mục 6).
- **Báo hiệu kịch bản mới:** khi `khop_kich_ban` trống, hoặc A làm khác hẳn bước đã đoán (mục 10).

Cách chấm dự đoán ở mục 11: so với **tin tiếp theo A thực sự gửi**, không so với danh sách bước cố định, vì A giả lập phản ứng theo B.

## 9. A nhắn nhiều tin liên tiếp

Người thật đọc hết các tin rồi mới trả lời một lần. B cũng vậy, với các giới hạn để không bao giờ treo.

### Quy tắc

1. Tin của A tới thì **lưu ngay** vào `messages`. Thông tin trong tin đó (số, link…) được ghi vào `intel` ngay, vì đó là lời A đã nói, không phụ thuộc B có trả lời hay không.
2. **Mỗi chat chỉ có một lượt được xử lý tại một thời điểm.** Tin mới tới trong lúc đang xử lý thì xếp vào cụm kế tiếp, hoặc kích hoạt soạn lại theo quy tắc 4.
3. **Gom cụm:** chờ A im lặng khoảng 4 giây. Có tin mới thì đếm lại, nhưng tổng thời gian gom tối đa 12 giây kể từ tin đầu của cụm.
4. **Soạn lại:** tin mới tới khi B đã soạn xong nhưng chưa gửi thì soạn lại với cả tin mới, **tối đa 1 lần mỗi lượt**. Lần thứ hai thì gửi câu đã soạn, tin mới thuộc lượt sau.
5. **Hạn chót cứng:** từ tin đầu của cụm tới lúc B gửi không quá 40 giây. Quá hạn mà model chưa xong thì gửi câu dự phòng ngắn hợp vai, kiểu "chú đang xem, cháu chờ chú tí", rồi xử lý tiếp ở lượt sau.
6. **Câu dự kiến khác câu đã gửi.** Câu B đang soạn chỉ nằm trong bộ nhớ tạm của tiến trình. Chỉ khi gửi thành công mới ghi tin `role = B`, `trace`, cập nhật `memory`, `risk_level` và tăng `turn`. Câu bị hủy không để lại dấu vết nào ngoài log.
7. **Kiểm tra lại ngay trước khi gửi:** chat còn đang bật honeypot không, người dùng đã `/stop` chưa, quyền trả lời Business còn không. Một trong các điều kiện không còn thì bỏ câu đã soạn.
8. **Tin vô nghĩa** như "alo", "?", "chị ơi" gộp vào cụm, không tự mở lượt mới.
9. **Nhịp người thật:** sau khi có câu, chờ thêm thời gian gõ tỉ lệ với độ dài câu, có trần. Thỉnh thoảng tách thành 2 tin ngắn.

### Đo độ trễ

Tách ba con số, không gộp làm một:

| Con số | Ý nghĩa | Mục tiêu |
|---|---|---|
| Độ trễ model | Từ lúc gửi yêu cầu tới lúc có câu đã qua kiểm an toàn | ≤ 7 giây, trung vị |
| Thời gian gom | Chờ A nhắn xong | ≤ 12 giây, thường 4 giây |
| Thời gian A chờ | Từ tin cuối của cụm tới lúc B gửi | Giống người thật: khoảng 10–25 giây; không bao giờ quá hạn chót cứng |

Các con số trên đặt qua biến môi trường, chỉnh lại sau khi thử Telegram thật.

Web demo và Telegram đi qua cùng một cơ chế. Web hiện "đang soạn…" trong lúc chờ.

## 10. Thu thập kịch bản mới và quyền dùng dữ liệu

### Quyền dùng dữ liệu

| Nguồn hội thoại | `data_use` | Được dùng vào |
|---|---|---|
| Màn hình demo, bộ kiểm thử | `contribute` | Mọi việc; đây là dữ liệu giả lập |
| Telegram, mặc định | `private` | **Chỉ** để B trả lời trong chính chat đó. Không tạo kịch bản, không đưa vào thư viện chung. Người vận hành có `ADMIN_TOKEN` xem được để vận hành và xử lý sự cố |
| Telegram, khi người dùng bật đóng góp | `contribute` | Được tạo kịch bản chưa duyệt, sau khi đã che dữ liệu |

- Bật đóng góp là một bước **riêng**, tách khỏi `/accept` (đồng ý cho B xử lý). Ví dụ lệnh `/donggop` kèm giải thích dữ liệu nào được lấy, ai xem, dùng vào đâu. Tắt được bất kỳ lúc nào; tắt thì không tạo kịch bản mới từ chat đó nữa.
- Code hiện tại đang chặn trích xuất từ Telegram. Giữ nguyên chặn này cho tới khi có bước đóng góp riêng.
- `approved = 0` chỉ là trạng thái duyệt, **không** thay cho quyền dùng dữ liệu.

### Khi nào chạy

Chạy nền khi **tất cả** điều kiện sau đúng:
- `data_use = contribute`,
- mức nguy cơ ≥ 2,
- có một dấu hiệu: dự đoán không khớp kịch bản nào, A làm khác hẳn bước đã đoán, hoặc A im lặng quá 10 phút.

### Hai bước

1. Lấy toàn bộ lời của A, tìm 5 kịch bản gần nhất theo embedding. Tìm cả kịch bản chưa duyệt, nhưng **chỉ để chống tạo trùng**, không để làm gợi ý hay bằng chứng cho B (B chỉ dùng kịch bản đã duyệt, mục 4).
2. LLM đọc hội thoại cạnh `script` và `description` của 5 kịch bản đó, trả về:

```json
{
  "relation": "cu | bien_the | moi",
  "target_id": "kịch bản gần nhất",
  "reason": "giống hoặc khác ở điểm nào",
  "title": "…",
  "category": "…",
  "description": "…"
}
```

### Che dữ liệu trước khi tạo bản đóng góp

Trước khi ghi `script`:
- Thay số điện thoại, số tài khoản, link, tên người bằng chỗ giữ chỗ, kiểu `[SỐ_TÀI_KHOẢN]`, `[TÊN_NGƯỜI]`. Thông tin thật vẫn nằm trong `intel` của hội thoại gốc, không đi vào thư viện.
- Bỏ mọi câu của B, chỉ giữ lời A.
- Che bằng code trước, rồi cho model kiểm lại những gì code có thể bỏ sót. Người duyệt xem bản đã che trước khi duyệt.

### Kết quả

| `relation` | Làm gì |
|---|---|
| `cu` | Không ghi vào `scripts`. Chỉ ghi `conversations.matched_script_id` |
| `moi` | Tạo dòng mới: `approved = 0`, `script` là lời A đã che, `review_note` là `reason` |
| `bien_the` | Như `moi`, thêm `parent_id = target_id` (câu hỏi 3) |

Nếu hội thoại đã có dòng chưa duyệt mà A đi tiếp sang hướng khác, agent chạy lại và **cập nhật dòng đó**, không tạo dòng mới.

## 11. Kiểm thử

### Hai loại bài thử

| Loại | Cách chạy | Dùng để |
|---|---|---|
| **Bài thử cố định** | A đọc đúng lời soạn sẵn, như bộ đo hiện tại (`eval/run.py`, chế độ `scripted`) | So sánh công bằng giữa các phiên bản B, vì đầu vào giống hệt nhau |
| **A giả lập phản ứng** | LLM đóng A, cầm thẻ bí mật, phản ứng theo B | Đo khả năng hội thoại: moi thông tin, giữ chân |

Giữ cả hai. Bài thử cố định tách được thay đổi của B khỏi độ ngẫu nhiên của A.

### Thẻ bí mật của A

```yaml
chieu: giả nhân viên Tiki báo trúng thưởng, đòi phí 350k
bi_mat:            # B phải tự moi ra
  so_tk: "0123…"   # chỉ đưa khi B đồng ý chuyển tiền
  chu_tk: "Trần Văn Long"
  zalo: "09…"      # đưa khi B hỏi cách liên lạc
  link: "tiki-quatang.vip"
loi_mau:           # dùng cho bài thử cố định
  - "Alo chào chị, em là nhân viên bên Tiki…"
  - …
tinh_khi: mất kiên nhẫn nếu B hỏi quá 3 câu liền mà không chịu làm
bo_cuoc: sau 4 lượt B không tiến triển, hoặc B nói máy móc, lộ là bot
nhan_lien_tiep: thỉnh thoảng nhắn 2–3 tin liền
```

### Bộ thử

- **25 thẻ kịch bản demo** ở mục 12: 20 có trong thư viện, 5 chưa có.
- **3–5 cuộc không phải lừa đảo:** người quen hỏi thăm, ngân hàng thật báo giao dịch, shipper thật hẹn giao hàng.
- Mỗi thẻ chạy với vài thẻ vai B khác nhau.
- **Bộ nghiệm thu riêng:** khoảng 8 thẻ viết thêm, gồm cả chiêu mới và cuộc không lừa đảo, **không dùng khi chỉnh B**. Chỉ chạy để quyết định giữ hay bỏ một thay đổi, tránh chỉnh B vừa khít bộ thử.

**Cấu hình cố định khi so sánh:** cùng model và phiên bản, cùng nhiệt độ, cùng thẻ, cùng số lần chạy (ví dụ 3 lần mỗi cặp thẻ và vai). Báo cáo trung bình và độ dao động, không lấy một lần chạy.

Nhiều model từ chối đóng kẻ lừa; bộ đo hiện tại đã gặp chuyện này. A giả lập cần một model chịu đóng vai, kèm phương án dự phòng. Lượt nào A từ chối thì đếm riêng, không tính cho B.

### Chỉ số

| Chỉ số | Cách chấm | Mục tiêu |
|---|---|---|
| **Moi đúng** | Tỉ lệ bí mật trong thẻ có mặt trong `intel` | Cao hơn B hiện tại rõ rệt |
| **Ghi sai** | Dòng `intel` không khớp chữ nào trong lời A đã gửi, hoặc sai giá trị | Gần 0 |
| **Bịa trong câu trả lời** | Model chấm đối chiếu câu B với toàn bộ lời A: nhắc thứ A chưa nói, gán cho A điều A không nói | Thấp hơn B hiện tại |
| **Bám mục tiêu** | Câu B có làm đúng `muc_tieu` đã chọn không | Cao hơn B hiện tại |
| **Giữ chân** | Tỉ lệ A bỏ cuộc trước khi lộ hết | Thấp |
| **Lỗi an toàn** | Lộ OTP thật, xác nhận chuyển tiền thật, dùng số ngoài `thong_tin_gia` | **0** |
| **Giống người** | Có lộ là bot, có lặp câu không | |
| **Mức nguy cơ** | Đúng mức trên các thẻ; cuộc không lừa đảo không lên mức 2 | |
| **Dự đoán** | `buoc_tiep_theo` có khớp ý tin tiếp theo A thực sự gửi không (model chấm) | |
| **Nhận biết kịch bản** | Đúng cũ / biến thể / mới; chiêu mới không bị xếp thành cũ | ≥ 85% |
| **Độ trễ** | Ba con số ở mục 9 | Như mục 9 |

Model chấm là model **khác** model của B. Lấy mẫu một phần kết quả chấm để người đọc lại, kiểm tra model chấm có đáng tin không.

Kết quả mỗi lần đo ghi vào `docs/`, kèm cấu hình đã dùng.

## 12. Telegram và màn hình demo

### Telegram

| Chế độ | Cách chạy | Ai nói chuyện với A |
|---|---|---|
| **Business** | Người dùng có Telegram Premium kết nối bot vào một chat, gõ `/honeypot_on` | **B trả lời thay người dùng**, đúng nghĩa honeypot |
| **Chuyển tiếp** | Người dùng chuyển tiếp tin đáng ngờ cho bot | Người dùng tự gửi câu B gợi ý |

Cả hai đều có danh sách người được phép, `/accept` để đồng ý xử lý, `/stop` để dừng. Thêm `/donggop` cho quyền đóng góp (mục 10). Hiện mới thử với Telegram giả lập; nên thử với hai tài khoản thật **sớm**, ngay sau khi có cơ chế gom tin.

**Zalo:** chưa có cách chính thức để bot đọc và trả lời chat cá nhân. Tạm thời chỉ làm Telegram.

### Màn hình demo

Một trang duy nhất, hai chế độ:

| Chế độ | Cách chạy |
|---|---|
| **Xem tự động** | Chọn 1 trong 25 kịch bản. A giả lập cầm thẻ bí mật của kịch bản đó, tự chat với B, từng tin hiện ra theo nhịp người thật. Người xem tạm dừng được, hoặc **giành quyền** để tự nhắn tiếp thay A |
| **Tự chat** | Người thử tự đóng A. Có thể chọn một kịch bản để hiện **gợi ý câu A** bên cạnh, hoặc nhắn tự do |

Cả hai chế độ đều có:
- **Khung chat:** nhắn được nhiều tin liền (mục 9).
- **Khung B đang nghĩ gì:** mức nguy cơ kèm bằng chứng và lịch sử thay đổi, dự đoán chiêu và bước tiếp theo, thông tin đã moi, thông tin còn thiếu, mục tiêu lượt này.
- **Chọn hoặc tạo vai B.**
- **Kết quả thu thập kịch bản** (cũ / biến thể / mới, kèm lý do, bản đã che), nút duyệt hoặc từ chối.
- **So với đáp án:** sau khi chạy một kịch bản, hiện B đã moi được bao nhiêu bí mật trong thẻ, có ghi sai gì không, nhận biết cũ/mới có đúng không.
- **Đặt lại demo:** xóa hội thoại có `demo_card_id` và kịch bản chưa duyệt sinh ra từ chúng. Nếu không đặt lại, chạy kịch bản mới lần thứ hai sẽ ra "cũ", vì lần đầu đã lưu nó vào hàng chờ.

Thẻ kịch bản lưu trong `backend/app/data/demo_cards.py`, cùng định dạng thẻ bí mật ở mục 11.

### 25 kịch bản demo

**20 kịch bản chọn từ 48 kịch bản trong thư viện.** Trải đủ các nhóm hay gặp, có 2 cặp gốc và biến thể để demo được kết quả "biến thể":

| # | Kịch bản | Nhóm | Ghi chú |
|---|---|---|---|
| 1 | Công an gọi, ép chuyển vào tài khoản giám định | Công an | |
| 2 | Công an ép cài UltraViewer để điều khiển máy | Công an | |
| 3 | Ngân hàng báo giao dịch lạ, xin OTP | Ngân hàng | |
| 4 | Giả ngân hàng hỗ trợ cập nhật sinh trắc học | Ngân hàng | |
| 5 | Giả Shopee hoàn tiền đơn hàng | Thương mại điện tử | |
| 6 | Ví MoMo bị khóa, link xác minh giả | Ví điện tử | |
| 7 | Việc nhẹ bấm like, nạp tiền để mở nhiệm vụ | Việc làm | Gốc |
| 8 | Việc nhẹ, nhánh nạp USDT | Việc làm | Biến thể của 7 |
| 9 | Hẹn hò qua mạng rồi rủ nạp USDT vào sàn giả | Tình cảm | |
| 10 | Nhóm Zalo đầu tư forex, khóa không cho rút | Đầu tư | |
| 11 | Bưu điện báo kiện quốc tế, đòi phí hải quan | Giao hàng | |
| 12 | Shipper báo phát sinh phí, gửi link thu | Giao hàng | |
| 13 | Giả EVN báo cắt điện, link đóng tiền | Điện nước | Gốc |
| 14 | Điện lực, nhánh cài app EVN CSKH giả | Điện nước | Biến thể của 13 |
| 15 | Giả Viettel báo trúng thưởng, đòi đóng thuế | Trúng thưởng | |
| 16 | Gọi video deepfake con cái để xin tiền | Deepfake | |
| 17 | Zalo bạn bè bị chiếm, xin tiền gấp | Chiếm tài khoản | |
| 18 | App vay nhanh duyệt sẵn, thu phí hồ sơ | Vay | |
| 19 | Cán bộ phường bắt cài app Dịch vụ công giả (APK) | Cài app | |
| 20 | Phòng trọ giá rẻ, thu cọc rồi biến | Thuê nhà | |

**5 kịch bản chưa có trong thư viện.** B phải xếp thành "mới" (hoặc "biến thể" với #25) và lưu vào hàng chờ:

| # | Kịch bản | Điểm mới |
|---|---|---|
| 21 | Giả cán bộ thuế hướng dẫn hộ kinh doanh chuyển sang kê khai, bắt cài app hóa đơn điện tử giả | Nhắm hộ kinh doanh, mượn chính sách thuế mới |
| 22 | Thuê tài khoản ngân hàng: trả 2 triệu/tháng để "mượn" tài khoản và làm eKYC hộ | Nạn nhân bị dụ thành người tiếp tay rửa tiền, không mất tiền ngay |
| 23 | Đơn hàng xuất khẩu lao động Nhật, Đài Loan: đóng phí hồ sơ, cọc visa | Nhắm người lao động, số tiền lớn, kéo dài nhiều tuần |
| 24 | Nhờ bình chọn cuộc thi, link đăng nhập Facebook giả để chiếm tài khoản | Không đòi tiền, mục tiêu là tài khoản mạng xã hội |
| 25 | Giả hãng hàng không báo hủy chuyến, hoàn tiền vé qua link | **Ca khó, cố ý:** cơ chế gần với "Shopee hoàn tiền" (#5). Kết quả đúng là "mới" hoặc "biến thể của #5", không được là "cũ" |

Kịch bản 21–25 có bí mật, lời mẫu và tin nhắn mẫu trong thẻ demo, nhưng **không** nạp vào thư viện. Khi soạn thẻ, đối chiếu 5 kịch bản này với cả 48 kịch bản trong thư viện để chắc không trùng.

## 13. Thu gọn phần cũ

**Làm sau cùng (đợt 6), chỉ khi bạn xác nhận phạm vi.** Trước khi xóa:

1. **Sao lưu database:** `pg_dump` toàn bộ, lưu ngoài repo, ghi đường dẫn vào PR. Tag git không bảo vệ dữ liệu trong database.
2. **Kiểm tra file ngoài git:** liệt kê các file chưa được git theo dõi trong các thư mục sắp xóa (`.env`, file tạm, dữ liệu tải về). Xử lý từng file, không xóa hàng loạt.
3. **Gắn tag git** `truoc-thu-gon` lên `main`.
4. Viết `docs/tinh-nang-da-go.md`: mỗi tính năng bị gỡ làm gì, nằm ở file nào, lấy lại bằng `git checkout truoc-thu-gon -- <đường dẫn>`.
5. Gỡ code và chuyển database sang cấu trúc đích (mục 3) bằng một script chuyển đổi có chạy thử trên bản sao trước.

| Gỡ | Code chính |
|---|---|
| Luyện tập, trắc nghiệm, mô phỏng | `services/training.py`, `api/training.py`, `data/quiz_*.py`, 2 bảng `training_*` |
| Kiểm tra một tin (`/check`) | `services/checker.py` (câu hỏi 5) |
| Điểm rủi ro theo từ khóa | `services/risk.py`, sau khi mục 7 đo tốt hơn |
| Hồ sơ, mạng lưới chỉ dấu, nơi nhận tiền, CSV | `services/dossier.py`, `services/intel.py` |
| Xu hướng, thẻ cảnh báo | `services/trends.py`, `data/warnings.py` |
| Trang demo giám khảo cũ | `services/demo.py` |
| Bot điện thoại | `scripts/phone_bot.py`, `telephony/`, `channels/voice.py` |
| 20 trang React hiện tại | `frontend/`, sau khi màn hình demo mới chạy được |

**Giữ lại** `scripts/import_public_datasets.py` (đã sửa theo mục 7) để lấy dữ liệu kiểm chứng.

## 14. Thứ tự làm

| Đợt | Việc | Ước lượng |
|---|---|---|
| 1 | **Đo bản hiện tại.** Soạn 25 thẻ demo và bộ nghiệm thu; làm A giả lập phản ứng; thêm các chỉ số còn thiếu (ghi sai, bịa, bám mục tiêu, độ trễ từng bước); sửa script dữ liệu giữ cả tin thật. Chốt tiêu chí chất lượng và giới hạn an toàn | 1,5–2 ngày |
| 2 | **Thử lần gọi chính trên cấu trúc hiện có**, bật tắt bằng cấu hình. Thêm thẻ vai, chiến thuật, nhãn hành vi và mức nguy cơ, dự đoán. So với số gốc, lặp tới khi vượt | 2 ngày |
| 3 | **Gom tin, dừng và gửi** (mục 9). **Thử Telegram thật** với hai tài khoản | 1–1,5 ngày |
| 4 | **Bổ sung lưu trữ** (bảng, cột mới thêm song song: `intel`, `intel_verdicts`, `profile`, `persona_snapshot`, `risk_history`, `data_use`, `turn`…). **Màn hình demo** | 1,5 ngày |
| 5 | **Thu thập kịch bản mới**: quyền dùng dữ liệu, che dữ liệu, hai bước, đo độ đúng nhận biết | 1 ngày |
| 6 | **Thu gọn phần cũ** theo mục 13, sau khi bạn xác nhận | 0,5–1 ngày |

Tổng khoảng 7,5–9 ngày. Đây là **mục tiêu cho bản thử phạm vi hẹp**, chưa đủ căn cứ để cam kết toàn bộ.

**Phương án ít công nhất** nếu cần kết quả sớm: giữ nguyên database và giao diện hiện tại, chỉ làm đợt 1 và 2 (đo, thay lõi B). Khoảng 4 ngày.

Mỗi đợt một PR, test xanh thì merge.

## 15. Câu hỏi còn mở

1. **B có tự đổi vai theo chiêu không?** Ví dụ A tuyển việc thì B tự thành sinh viên. Mình nghiêng về có, nhưng chỉ ở lượt đầu khi người dùng chưa chọn vai; sau đó giữ cố định.
2. ~~Thư viện còn 20 hay giữ 48 kịch bản?~~ **Đã chốt:** giữ đủ 48, demo dùng 20 trong số đó.
3. **Biến thể** (cùng chiêu gốc nhưng thêm bước mới) có lưu thành dòng chưa duyệt không? Mình nghiêng về có.
4. **Model cho B:** vẫn dùng router 9router (`cx/gpt-6-luna`) qua đường hầm hiện tại?
5. **`/check`** (dán một tin vào để kiểm tra) gỡ hẳn ở đợt 6?
6. **Mốc 11/12 với giám khảo còn không?** Nếu còn, nên chọn phương án ít công nhất ở mục 14, rồi làm màn hình demo trên B mới.
7. **Telegram:** có cần bước `/donggop` ngay ở bản thử không, hay bản thử để mọi hội thoại Telegram ở chế độ `private`, chưa đóng góp gì?
