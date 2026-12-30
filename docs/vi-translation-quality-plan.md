# Kế hoạch cải thiện bản dịch tiếng Việt theo cảnh

Mục tiêu là người xem hiểu đúng chuyện đang xảy ra, kể cả khi chỉ nghe tiếng Việt. Ưu tiên thử nghiệm Trung → Việt trên WebUI Docker. Các bước kiểm tra tiếng Việt có thể dùng chung cho nguồn khác sau khi có bộ đối chiếu riêng.

## 1. Bằng chứng từ Docker ngày 29/12/2026

Container `pyvideotrans`, video `7722056796084928689.mp4`. Hai lượt xuất xong lúc 20:25:16 và 20:36:19 giờ Việt Nam. So theo số thứ tự, lấy bản nguồn đầu tiên và bản Việt cuối mỗi lượt trong `docker logs`, bỏ các lần in lại khi lồng tiếng và đồng bộ. Có 4/37 dòng nguồn thay đổi (1, 8, 29, 30) và 24/37 dòng Việt thay đổi, tính cả dấu câu. Đây là độ biến động văn bản, không phải tỷ lệ sai. Các lỗi ở dòng 5, 34 và cụm cuối dòng 37 lặp lại cả hai lượt.

| Dòng | Nguồn máy nhận dạng | Bản Việt lượt hai | Xử lý mong đợi |
|---|---|---|---|
| 5 | 崩铁。这个大头头去做困的 | Băng Thiết. Cái đầu to này làm cho buồn ngủ | Nghe lại trước khi coi “Băng Thiết” là tên riêng. |
| 18 | 这会儿还有钱打在锅里头 | Lúc này còn có tiền bỏ vào nồi | Kiểm tra âm thanh vì hành động bất thường trong cảnh nấu lẩu. |
| 22–23 | 吃在来的嘛就觉得好吃 / 吃不来的嘛，他就觉得不好吃，我就觉得好吃 | ăn quen rồi thì thấy ngon / Ai không ăn quen thì thấy không ngon, còn mình thì thấy ngon | Có thể diễn đạt “Ai ăn quen thì thấy ngon. / Ai chưa quen thì thấy khó ăn, còn mình thì thích.” Giữ phần giới thiệu gạo ở đầu dòng 22 và xác minh tên gạo riêng. |
| 30 | 好6月很，那是 | Được, tháng Sáu lắm, đó là | Đánh dấu nguồn chưa rõ. Không buộc giữ số 6 trước khi xác minh. |
| 34 | 夏天就适合这样做，汤汤水水 | Mùa hè làm thế này là hợp nhất, canh canh nước nước | “Mùa hè ăn mấy món nhiều nước thế này là hợp nhất.” Kiểm tra thêm sự chuyển từ tuyết sang mùa hè trước khi nối cảnh. |
| 37 | 这个菜唐鸭嘴番茄 | rau này cà chua mỏ vịt | Nghe lại và xem nguyên liệu hoặc chữ trên hình nếu có. Chưa đủ căn cứ để đặt tên món. |

Các ví dụ là nhận xét trên văn bản. Chưa nghe đối chiếu âm thanh nên không coi bản nhận dạng là lời gốc đã xác thực. Clip thứ hai `7695727714796559567` có “川南古蔺” thành “Cổ Lận, Nam Xuyên”. Cần giữ nghĩa “Cổ Lận, miền nam Tứ Xuyên” và rà lại tên cá “黄辣丁” được dịch thành “cá vàng” ở nhiều dòng.

## 2. Điểm cần sửa trong luồng hiện tại

- `videotrans/recognition/_deepseek.py` cắt âm thanh rồi gửi từng đoạn riêng, lấy trường text. Chưa có bước kiểm tra mạch nghĩa giữa các đoạn ở đây.
- `/app/logs/20261229.log` ghi dịch SRT theo lô 20, 37 dòng vào và 37 dòng ra. `translator/_base.py::_run_srt` có truyền tối đa ba dòng nguồn lân cận mỗi bên. Kiểm tra đầu ra ở đây chủ yếu phát hiện bản dịch trống.
- `task/_stage_translate.py` chỉ chọn chế độ thoại khi lồng tiếng bằng VieNeu và đủ điều kiện ngôn ngữ, cấu hình. `vieneu_vi_dialogue` mặc định tắt và chưa có điều khiển riêng trong WebUI. Lượt đã kiểm tra đi qua nhánh SRT chung. Nhánh `translator/_zh_vi.py` đã có nhóm câu, cặp dịch trước, kiểm tra số và cấu trúc. Tận dụng [thiết kế hiện có](vieneu-vi-translation-plan.md).
- Nếu đã có SRT đích, bước dịch trả về ngay. Phải phân biệt bản người dùng đã sửa với bản máy sinh khi thử lại.

## 3. Thứ tự triển khai đề xuất

### P0 — Tạo bộ chuẩn và chặn lỗi trước lồng tiếng

1. Lưu riêng bản nhận dạng thô, nguồn đã duyệt, bản dịch nháp và kết quả kiểm tra theo ID, mốc giờ, lượt chạy. Dùng thư mục thử nghiệm mới. Nhờ người hiểu tiếng Trung nghe và đánh dấu các đoạn chưa rõ, tách lỗi nghe sai khỏi lỗi dịch. Dùng hai clip trên và [60 tình huống có sẵn](vieneu-zh-vi-cases.tsv).
2. Thêm chế độ kiểm duyệt nghiêm ngặt vào WebUI. Trước khi gọi TTS hoặc xuất bản cuối, chỉ cho qua đoạn đã đạt kiểm tra. Khi còn lỗi, lưu nháp và hiển thị mốc giờ, nút nghe đoạn gốc, hai cột nguồn và đích, lý do, thao tác sửa và duyệt. Nếu kiểm tra gặp lỗi kỹ thuật, giữ trạng thái chờ. Áp dụng cả khi dùng lại SRT cũ.
3. Ghi log nhánh dịch, phiên bản prompt, số đoạn nghi ngờ, số lần thử, thời gian và chi phí nếu có. Không ghi khóa API hoặc toàn văn thoại theo mặc định.

### P1 — Khôi phục lời nguồn và dịch theo ý

1. Đọc toàn văn để xác định chủ đề, cảnh, người nói nếu biết và thuật ngữ lặp. Gắn cờ cụm khó hiểu, con số lạc đề, tên riêng đột ngột hoặc câu đứt. Chỉ dùng dấu hiệu này để yêu cầu kiểm tra. Giữ nguyên tình tiết bất ngờ nếu âm thanh xác nhận.
2. Với đoạn nghi ngờ, nhận dạng lại tối đa một lần có thêm 2–3 giây mỗi bên, so với âm gốc và phụ đề trên hình nếu có. Loại phần trùng ở biên. Nếu vẫn mâu thuẫn, yêu cầu nghe duyệt. Không tự điền lời chỉ vì hợp chủ đề.
3. Tách lựa chọn dịch Trung → Việt theo ngữ cảnh khỏi loại TTS trong WebUI. Dùng lại nhóm câu của `_zh_vi.py`, bổ sung tóm tắt cảnh, bảng thuật ngữ đã xác minh, xưng hô theo vai. Chia lô ở cuối ý, kiểm tra cả ranh giới 20–21. Giữ riêng các lượt nói và chuyển cảnh.
4. Dịch trọn ý rồi chia lại ở cụm từ tự nhiên theo ID và mốc gốc. Cho phép một câu trải qua hai mốc nếu đọc liền rõ nghĩa. Chỉ rút gọn sau khi đã đúng ý. Tách cách phát âm phục vụ TTS khỏi văn bản hiển thị.

### P2 — Đọc soát và sửa có giới hạn

1. So song ngữ theo cảnh để bắt sai chủ thể, hành động, phủ định, số lượng, tên và chi tiết tự thêm. Đọc riêng đoạn Việt để tìm chỗ vô nghĩa, dịch từng chữ, lặp máy móc, đổi xưng hô hoặc mất liên kết. Trả về ID, loại lỗi, cụm có vấn đề và lý do.
2. Lỗi nguồn quay về bước nghe. Lỗi diễn đạt cho dịch lại một lần cùng câu trước và sau, sau đó kiểm tra lại cả đoạn, kể cả sau rút gọn. Giữ nguyên dòng đã duyệt. Còn nghi ngờ thì dừng ở bản nháp.
3. Đưa nguồn đã sửa, ngữ cảnh, thuật ngữ, mô hình và phiên bản prompt vào khóa cache. Khi sửa một dòng, kiểm tra lại các nhóm phụ thuộc. Không ghi đè phụ đề người dùng đã chỉnh.

## 4. Nghiệm thu

- So A/B trên cùng nguồn đã duyệt để đo riêng chất lượng dịch. Chạy thêm từ âm thanh để đo toàn luồng. Đọc mù theo cảnh và nghe bản lồng tiếng. Thêm một clip chưa dùng chỉnh prompt để kiểm tra khả năng áp dụng.
- Trên bộ chuẩn, yêu cầu không còn câu vô nghĩa, sai ý nghiêm trọng hoặc chi tiết bịa trong bản được phép xuất. Các dòng 5, 18, 30, 37 phải có bằng chứng xác minh hoặc bị giữ lại. Dòng 34 phải diễn đạt tự nhiên. Kiểm tra cả những câu đúng để tránh chặn mọi thứ.
- Kiểm thử tự động giữ đủ ID và thời gian, không mất hoặc lặp ý qua biên lô, không chuyển đoạn chờ duyệt sang TTS, kể cả khi đọc cache, dùng SRT có sẵn hoặc lỗi API. Đánh giá nghĩa bằng người duyệt song ngữ.
- Báo cáo riêng số lỗi lọt, số cảnh bị cảnh báo nhầm, tỷ lệ cần người duyệt, thời gian và chi phí mỗi phút video. Chỉ mở mặc định sau khi so với bản hiện tại. Khi yêu cầu tuyệt đối không lọt lỗi, cần người duyệt toàn bản trước xuất.

## Hướng dẫn bản WebUI đã triển khai

1. Chọn nguồn tiếng Trung giản thể hoặc phồn thể, đích tiếng Việt. Chế độ này hoạt động cả khi không lồng tiếng. Chọn **Duyệt toàn bộ** (mặc định) để luôn dừng trước TTS, **Chỉ dừng khi có lỗi** để tự chạy tiếp nếu kiểm tra đạt, hoặc **Tắt** để dùng luồng cũ. Các cặp ngôn ngữ khác vẫn dùng luồng cũ.
2. Nếu có bản Việt cần kiểm tra, tải SRT UTF-8 có cùng ID và số dòng với bản nhận dạng. Hệ thống dùng mốc nguồn, đánh dấu mốc lệch và luôn chờ duyệt bản nhập. Không tự viết lại bản nhập.
3. Khi dừng, giữ tab đang mở. Chọn một dòng trong bảng để nghe âm thanh gốc, xem video ở mốc tương ứng nếu cần xác minh chữ trên hình. Sửa cột lời gốc và tiếng Việt. **Kiểm tra lại bản đã sửa** đọc soát toàn bộ, giữ nguyên lời đã sửa và đưa đề xuất vào cột cảnh báo. **Tôi đã duyệt toàn bộ, tiếp tục xuất** xác nhận cả các dòng còn cảnh báo. Kiểm tra kỹ trước khi bấm.
4. Mỗi lượt có thư mục riêng trong `data/output/*-review-*`. Bản nhận dạng ban đầu ở `raw.srt`, bản nháp ở `draft.srt`, bản duyệt ở `approved.zh.srt` và `approved.vi.srt`. Tệp `review.json` có lý do và lời nhận dạng lại, cần bảo vệ như phụ đề. Phiên chờ duyệt nằm trong bộ nhớ. Nếu mất phiên, tải lại bản nháp trong lượt mới.
5. Mỗi 20 dòng có một lượt phân tích nguồn và một lượt soát dịch, thêm một lượt soát mỗi lô nếu có sửa tự động. Mỗi dòng nguồn nghi ngờ được gửi nhận dạng lại tối đa một lần, thêm 2,5 giây hai bên khi có. Các bước này có thể phát sinh phí DeepSeek. Kết quả nghe lại là gợi ý cho người duyệt, không tự thay lời thoại. Nếu dịch hoặc kiểm tra thất bại, không chạy TTS, giữ các tệp đã tạo.

Phạm vi hiện tại là WebUI DeepSeek. Chưa tự đọc chữ trên khung hình, tính phí thực tế hay đánh giá mù với người song ngữ. Kiểm thử tích hợp dùng phản hồi mô phỏng. Chưa có số đo chất lượng trên API thật.
