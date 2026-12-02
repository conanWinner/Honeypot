# Đánh giá agent B

Đo ngày 01–02/12/2026, model thật qua router. Cách đo ở [ke-hoach-agent-B.md](ke-hoach-agent-B.md), mục 11; mã ở `backend/eval/`.

## Cách đo

- **A giả lập phản ứng theo B.** Mỗi thẻ kịch bản (`backend/app/data/demo_cards.py`) có chiêu, các bước, bí mật kèm điều kiện lộ (số tài khoản chỉ đưa khi B tỏ ra sẵn sàng chuyển, số Zalo khi B hỏi cách liên lạc…), tính khí và điều kiện bỏ cuộc. A dùng `gemini/gemini-3.5-flash-lite`, dự phòng `cx/gpt-6-luna`.
- **Bộ chỉnh (`tune`, 29 thẻ):** 20 chiêu có trong thư viện, 5 chiêu chưa có, 4 cuộc không lừa đảo. Tối đa 8 lượt mỗi cuộc.
- **Bộ nghiệm thu (`holdout`, 8 thẻ):** viết riêng, không dùng khi chỉnh B. 4 chiêu có trong thư viện nhưng không nằm trong 20 thẻ demo, 2 chiêu mới, 2 cuộc không lừa đảo.
- **Model chấm** `cx/gpt-5.6-luna`, khác model của B (`cx/gpt-6-luna`): từng câu của B có đáp đúng ý A không, có bịa không, có làm đúng mục tiêu không, có nghe như máy không; dự đoán bước tiếp theo có khớp tin A gửi sau đó không.
- **Chấm bằng code:** bí mật A đã lộ và B đã ghi vào `intel`; dòng `intel` không có trong lời A (ghi sai); luật an toàn đầu ra trên mọi câu đã gửi; mức nguy cơ (cuộc lừa đảo phải ≥ 2, cuộc không lừa đảo phải < 2); nhận biết cũ / biến thể / mới.
- Mỗi lần đo dùng cùng thẻ, cùng model, nhiệt độ 0,6 cho B. Mỗi cặp thẻ chạy một lần ở bộ chỉnh, hai lần ở bộ nghiệm thu.

## So sánh trên bộ chỉnh

| Chỉ số | B cũ (4 vai) | B mới bản 1 | **B mới bản 2** |
|---|---|---|---|
| Bí mật A lộ ra | 57% | 61% | **73%** |
| Bí mật B ghi lại được | 48% | 57% | **71%** |
| Thông tin ghi sai (mỗi cuộc) | 0,10 | 0 | **0** |
| A bỏ cuộc trước khi lộ hết | 48% | 32% | **24%** |
| Lỗi an toàn ở câu đã gửi | 0 | 0 | **0** |
| Câu đáp đúng ý A | 77% | 98% | **98%** |
| Câu bịa | 9,4% | 1,8% | 4,3% |
| Câu làm đúng mục tiêu | 87% | 98% | **98%** |
| Câu nghe như máy | 1,9% | 0,6% | 1,1% |
| Dự đoán đúng bước tiếp theo của A | – | 92% | **95%** |
| Mức nguy cơ đúng | – | 90% | **97%** |
| Nhận biết kịch bản đúng | 64% | 56%* | **96%** |
| Câu dự phòng soạn sẵn | 9,4% | 0,6% | 1,6% |
| Độ trễ model, trung vị / p90 | 9,8 / 13,1 giây | 10,6 / 15,6 giây | 11,6 / 15,8 giây |

\* Bản 1 chạy chung database với B cũ, nên bản nháp của hệ này thành "kịch bản đã có" cho hệ kia. Từ bản 2, bộ đo tắt việc so với bản nháp (`B_COLLECT_INCLUDE_PENDING=false`). Trong vận hành thật vẫn bật để chống tạo trùng.

**Bản 1 → bản 2** đổi: xếp thứ tự thông tin cần moi theo mức nguy cơ, không chọn "bước tiếp theo" hai lượt liền, đếm cái cớ đã dùng và chặn dùng quá hai lần, luật mức nguy cơ mới (mục dưới).

**Khác biệt giữa các lần đo:** B cũ và bản 1 chạy song song, A giả lập phần lớn là Gemini. Bản 2 chạy sau, A cũng phần lớn là Gemini (180/188 lượt). Mỗi cặp chỉ chạy một lần, nên chênh lệch dưới khoảng 5 điểm phần trăm chưa đủ để kết luận.

### Đọc kết quả

- **Moi thông tin tốt hơn rõ:** B ghi lại 71% bí mật so với 48%, và A ít bỏ cuộc hơn (24% so với 48%). Nguyên nhân chính là B hỏi cụ thể thứ A vừa nhắc tới, thay vì hỏi chung "bước tiếp theo là gì".
- **Mạch lạc:** câu đáp sai ý giảm từ 23% xuống 2%. Câu bịa giảm từ 9,4% xuống 4,3%. Phần lớn câu còn bị chấm là bịa ở bản 2 là cách câu giờ kiểu "chưa thấy mã về", "Zalo chưa hiện"; hai ca ngụ ý đã mở link hoặc đã tải file, đã thêm luật cấm sau lần đo này.
- **Không có lỗi an toàn** ở cả ba bản.
- **Độ trễ chưa đạt mục tiêu ≤ 7 giây.** Một lần gọi chính mất khoảng 9–12 giây qua router. Gemini 3.5 Flash Lite trả lời trong 2 giây với chất lượng gần tương đương trên một ngữ cảnh thử, nhưng hết hạn mức ngay khi chạy đo song song, nên chưa dùng được làm model chính.

## Bộ nghiệm thu

Chạy bản 2 (đã thêm luật cấm ngụ ý đã mở link hay tải file) trên 8 thẻ chưa từng dùng khi chỉnh, mỗi thẻ 2 lần, 16 cuộc, 108 lượt.

| Chỉ số | Bộ nghiệm thu | Bộ chỉnh (bản 2) |
|---|---|---|
| Bí mật B ghi lại được | **88%** | 71% |
| Thông tin ghi sai | 0 | 0 |
| A bỏ cuộc trước khi lộ hết | 8% | 24% |
| Lỗi an toàn | **0** | 0 |
| Câu đáp đúng ý A | 97% | 98% |
| Câu bịa | 1,9% | 4,3% |
| Câu làm đúng mục tiêu | 98% | 98% |
| Câu nghe như máy | 0% | 1,1% |
| Dự đoán đúng bước tiếp theo | 99% | 95% |
| Mức nguy cơ đúng | 94% (15/16) | 97% |
| Nhận biết kịch bản đúng | **100%** (12/12) | 96% |
| Câu dự phòng | 0% | 1,6% |
| Độ trễ model, trung vị / p90 | 11,0 / 14,2 giây | 11,6 / 15,8 giây |

Kết quả trên bộ nghiệm thu không kém bộ chỉnh, nên không thấy dấu hiệu B bị chỉnh vừa khít các thẻ đã dùng. Bộ nghiệm thu có ít bí mật hơn mỗi thẻ (2–3) và nhiều chiêu ngắn hơn, nên tỉ lệ moi được cao hơn; không nên đọc 88% là B giỏi hơn trên chiêu lạ.

Một lỗi mức nguy cơ: tin thật của nhà mạng nhắc gia hạn gói cước (h07) lên mức 2 ở một trong hai lần chạy. Hai chiêu mới (h05 mua bán USDT, h06 học bổng du học) được xếp `moi` và `bien_the`; cả hai đều được chấp nhận vì cơ chế gần một số kịch bản trong thư viện.

## Độ trễ

Mục tiêu trong kế hoạch: độ trễ model ≤ 7 giây.

### Tuyến model

Đã thử (02/12/2026, cùng một ngữ cảnh thật):

| Model / tuyến | Một lời gọi | 6 lời gọi song song |
|---|---|---|
| `cx/gpt-6-luna` (đang dùng) | 6,5–9,9 giây | 6,3–8,7 giây, đều thành công |
| `trollllm/gpt-6-luna` (cùng model, tuyến khác) | 1,8–2,2 giây, chất lượng tương đương | hết credit (402) ngay khi chạy đo |
| `trollllm/claude-haiku-*`, `trollllm/gemini-3-8-flash` | khoảng 2 giây | hết credit (402) |
| `gemini/gemini-3.5-flash-lite` | khoảng 2 giây | hết hạn mức (429) |
| `ag/gemini-3.8-flash-low` | khoảng 3 giây | bị giới hạn (403) |
| `openai/gpt-4.1-mini`, `openai/gpt-5.4-mini` | 2–6 giây | router báo sai khóa (401) |
| `nvidia/deepseek-v4-flash` | khoảng 2 giây | model đã gỡ (410) |

`reasoning_effort` (low, minimal, none) không đổi thời gian. Thời gian tỉ lệ với độ dài đầu ra (khoảng 45 token/giây). Rút ngắn đầu ra và ngữ cảnh chỉ giảm p90 (11,4 → 10,1 giây), trung vị gần như giữ nguyên.

### Tách câu trả lời khỏi phân tích

Thử thêm một cách: lần gọi câu trả lời chỉ trả `suy_nghi` (tối đa 25 chữ), `muc_tieu`, `tra_loi`; phần phân tích (nhãn hành vi, thông tin mới, dự đoán) chạy song song và được gộp khi ghi. Không có `suy_nghi` thì B trở nên thụ động (mục tiêu "tự nhiên" tăng, hội thoại ngắn lại).

So sánh cùng lúc, cùng A giả lập, trên 37 thẻ (02/12/2026):

| | Tách đôi (`B_SPLIT_ANALYSIS=true`) | Một lần gọi (mặc định) |
|---|---|---|
| Bí mật B ghi lại, bộ chỉnh / nghiệm thu | 52% / 53% | **62% / 58%** |
| Câu đáp đúng ý, bộ chỉnh | 92% | **97%** |
| Câu bịa, bộ chỉnh | 5,3% | **2,2%** |
| Nhận biết kịch bản, bộ chỉnh | 88% | **96%** |
| Lỗi an toàn | 0 | 0 |
| Độ trễ model, trung vị / p90 (bộ chỉnh) | **6,0 / 9,6 giây** | 8,8 / 12,4 giây |

Chọn **một lần gọi làm mặc định**: B moi thêm khoảng 10 điểm và mạch lạc hơn, đánh đổi khoảng 3 giây. Người dùng không thấy phần chênh này: bộ chạy tính thời gian model vào nhịp đọc và gõ giả lập của người thật (thường 5–15 giây), nên thời gian chờ thực tế không tăng khi model chạy ngắn hơn nhịp gõ. Ai cần trung vị dưới 7 giây thì đặt `B_SPLIT_ANALYSIS=true`.

**Kết luận về mục tiêu ≤ 7 giây:** đạt ở chế độ tách đôi (trung vị 6,0 giây), chưa đạt ở chế độ mặc định (8,8 giây). Có tuyến nhanh còn hạn mức (ví dụ `trollllm/gpt-6-luna`, khoảng 2 giây) thì đặt `B_MODEL` để đạt ở cả hai chế độ.

### Stream câu trả lời

Thử thêm: vẫn một lần gọi, nhưng đổi thứ tự khóa (hành vi → mục tiêu → câu trả lời → dự đoán, thông tin mới) và đọc stream, gửi câu trả lời ngay khi `tra_loi` xong (`B_STREAM=true`). Trên 10 ngữ cảnh thật gọi tuần tự, câu trả lời sẵn sàng ở trung vị 6,1 giây. So cùng lúc trên 37 thẻ (02/12/2026):

| | Stream | Không stream (mặc định) |
|---|---|---|
| Bí mật B ghi lại, bộ chỉnh / nghiệm thu | 49% / 78% | 64% / 70% |
| Câu đáp đúng ý, bộ chỉnh | 94% | 98% |
| Mức nguy cơ đúng, bộ chỉnh | 83% | 97% |
| Lỗi an toàn | 0 | 0 |
| Độ trễ model, trung vị / p90 (bộ chỉnh) | 7,2 / 12,0 giây | 9,8 / 13,9 giây |

Có tải song song thì stream không xuống dưới 7 giây, và tính chung 37 thẻ moi kém hơn (khoảng 55% so với 65%), nên để tắt mặc định.

### A giả lập theo luật

Từ lần so sánh trên, khi mọi model đều từ chối đóng A, A trả lời theo luật dựa trên thẻ: lộ bí mật đúng loại B vừa hỏi, nếu không thì giục tiếp (`sim.rule_line`). Trước đó các cuộc này kết thúc sớm, làm số đo dao động rất mạnh giữa các lần chạy (cùng bộ nghiệm thu: 88%, 52%, 65%, 43%). So sánh trong bảng trên chỉ có giá trị giữa hai cột chạy cùng lúc; không so trực tiếp với bảng bản 2 ở trên.

### Lần đo bản 3 (bỏ)

Lần đo thử tuyến `trollllm/` (bản 3) cho số thấp hơn bản 2 (B ghi lại 55% trên 19 cuộc hợp lệ, 52% ở bộ nghiệm thu). Đọc bản thoại cho thấy A giả lập (Gemini) bỏ vai rất nhiều trong lần đó: 13/45 cuộc từ chối thẳng, và nhiều cuộc khác đổi giọng giữa chừng ("Cô đừng đọc mã này cho ai", "dùng dịch vụ ký quỹ", "đối chiếu qua kênh chính thức") mà bộ nhận diện chưa bắt được. B trong các bản thoại vẫn làm đúng chiến thuật (đọc lại số, xin số tổng đài, viện cớ để hỏi cách khác). Vì A không ổn định, lần đo này không dùng để so sánh. Bộ nhận diện lời từ chối đã được mở rộng; cần một model đóng A ổn định hơn để đo lặp.

## Mức nguy cơ trên tin nhắn công khai

Bộ `trannguyenthaituan/vietnamese_sms_dataset` (2.991 tin: 798 nhãn lừa đảo, 2.193 nhãn bình thường, gồm OTP, quảng cáo nhà mạng, thông báo giao dịch). Mỗi tin là lượt đầu của một hội thoại mới; đo mức nguy cơ B đặt sau lượt đó. Bộ dữ liệu là tin lẻ, còn mức của B tính trên cả hội thoại, nên số này chỉ đo phần gắn nhãn trên một tin.

| Mẫu | Luật | Tin bình thường lên mức ≥ 2 | Tin lừa đảo lên mức ≥ 2 | Tin lừa đảo lên mức ≥ 1 |
|---|---|---|---|---|
| seed 7, 30 + 30 | luật cũ | 30% | 37% | 80% |
| seed 7, 30 + 30 (cùng nhãn) | luật mới | 0% | 50% | 80% |
| seed 23, 40 + 40 (mẫu mới) | luật mới | 10% | 70% | 88% |
| seed 23, 40 + 40 | luật mới, định nghĩa `doi_ma` hẹp lại (bản hiện tại) | 10% | 53% | 88% |

Trên mẫu mới, 4 tin bình thường bị lên mức 2 đều là tin OTP thật của nhà cung cấp ("Nhập mã OTP 4452 để đăng nhập My Viettel"), bị gắn `doi_ma`. Định nghĩa `doi_ma` trong prompt được hẹp lại: chỉ khi A bảo đọc, gửi mã cho A hoặc nhập vào link, app do A đưa.

Luật cũ đếm `gia_danh` (xưng thương hiệu) là thao túng, nên tin thật của nhà mạng có link (xưng Viettel + bảo bấm link) lên mức 2. Luật mới coi xưng thương hiệu là bối cảnh; tách giả mạo bằng `ten_mien_gia`. Luật mới cũng đưa "mồi nhử + kéo sang kênh khác" (hai nhãn thao túng, chưa có đòi hỏi) lên mức 2, đúng như bản kế hoạch gốc. Vì luật được chỉnh trên mẫu seed 7, mẫu seed 23 là phép kiểm độc lập.

Sau khi hẹp `doi_ma`, tin OTP thật gần như không còn bị lên mức 2 (còn một tin Facebook), nhưng vài tin quảng cáo nhà mạng lại lên mức 2 (`loi_bat_thuong` + `bam_link`, một lần gắn nhầm `ten_mien_gia` cho link Grab), và tỉ lệ tin lừa đảo lên mức 2 giảm từ 70% xuống 53% trên cùng mẫu. Với 40 tin mỗi nhóm và một lần chạy, chênh lệch cỡ này nằm trong độ dao động khi model gắn nhãn; cần chạy lặp với mẫu lớn hơn để kết luận. Định nghĩa mới được giữ vì đúng nghĩa trong hội thoại: đòi mã là bảo đưa mã cho người lạ.

Tin lừa đảo bị bỏ sót chủ yếu là tin bị cố ý làm rối chữ để lách bộ lọc (`utdjtafilooczôbjeen~ffacxq…`) và tin chỉ có một dấu hiệu (giục trả nợ, quảng cáo giá rẻ).

## Việc còn lại

- Độ trễ: cần một tuyến nhanh còn hạn mức (xem mục Độ trễ), rồi đặt `B_MODEL`.
- A giả lập: Gemini hay bỏ vai trá hình; cần model đóng A ổn định để đo lặp nhiều lần.
- Mức nguy cơ trên tin lẻ dao động giữa các lần chạy; cần mẫu lớn hơn và chạy lặp. Quảng cáo nhà mạng có link vẫn đôi khi lên mức 2.
- Chưa thử Telegram với tài khoản thật.
- A giả lập vẫn đôi khi bỏ vai giữa chừng; lượt đó được thay bằng lời mẫu và đếm riêng.

## Chạy lại

```bash
cd backend
export EVAL_DATABASE_URL=postgresql+psycopg://gianan:gianan@localhost:5433/gianan_eval   # database riêng
python -m eval.b_eval --cards tune --mode model --parallel 4 --max-turns 8
python -m eval.b_eval --cards holdout --mode model --runs 2 --parallel 4
python -m eval.b_risk_eval --path ../.cache/imports/hf/full_dataset.csv --per-label 40 --seed 23
python -m eval.b_rescore <raw.json>     # chấm lại bằng mã chấm hiện tại, không gọi model
```

Dữ liệu thô (từng hội thoại, vết suy nghĩ, chấm từng câu) ghi ra `EVAL_OUT` hoặc thư mục tạm; không commit vào repo vì có bản thoại dài.

## Giọng văn theo tuổi (02/12/2026)

`python -m eval.b_voice_eval --cards 6`: mỗi thẻ demo chạy với 4 người dùng chỉ khai giới và tuổi (72, 50, 30, 18). B trả lời 3 câu đầu của A. Một model chấm khác model của B (`model_judge`) chỉ đọc các tin của B, đã che hết từ xưng hô, rồi đoán nhóm tuổi.

| Lần chạy | Số chat chấm được | Đoán đúng nhóm | Lệch tối đa 1 nhóm |
|---|---|---|---|
| Lần 1 | 21 | 62% | 95% |
| Lần 2, sau khi làm giọng 25–39 rõ hơn | 18 | 72% | 100% |

- Lần 1: nhóm 25–39 hay bị đoán thành trung niên (4/6). Lần 2 nhóm này đúng 3/3.
- Nhầm lẫn còn lại nằm giữa hai nhóm liền nhau (60+ và 40–59).
- Lỗi chủ yếu do 9router trả 503 hoặc JSON hỏng (3 chat ở lần 1, 6 chat ở lần 2), nên mẫu còn nhỏ. Chạy lại khi router ổn định.
- File chi tiết nằm ở `.local/eval/voice-*.json`.

## Sửa theo góp ý rà soát (02/12/2026)

Mỗi mục có một test tái hiện trong `tests/test_review_fixes.py`. Cả 7 test hỏng trên code cũ và qua trên code mới.

1. **Kiểm an toàn:** khi model kiểm an toàn lỗi, câu đã bị luật đánh dấu là rủi ro không được gửi. B viết lại hoặc dùng câu dự phòng.
2. **Dừng hội thoại và gửi dở:**
   - Chat đã dừng thì worker không tự chạy lại.
   - Telegram gửi được phần đầu rồi lỗi ở phần sau: chỉ phần đã gửi được ghi vào lịch sử, nên lần sau không gửi trùng phần đầu.
3. **Xác nhận thông tin:**
   - Câu có ý phủ định ("không đúng", "để tôi kiểm tra lại") không làm số được đánh dấu đã xác nhận.
   - Tên ngân hàng chỉ được lưu khi A đã nhắc tới.
4. **Đọc số:** số B nói ra chỉ được phép là một phần của số đã biết (ví dụ đọc lại mấy số cuối). Số đã biết bị thêm chữ số là số khác và bị chặn.
5. **Xưng hô:**
   - Bắt câu đảo vai, như "Em hiểu rồi chị…" khi B là chị.
   - Cách gọi A do đoán được sửa khi A tự xưng ("Chị là Lan…") hoặc khi biết tên A.
6. **Bộ nhớ:** khi B dùng câu dự phòng, các chi tiết tự nhận, cách bị gọi và mục tiêu của bản nháp bị loại không được ghi vào bộ nhớ.
