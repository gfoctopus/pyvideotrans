# Kế hoạch nâng cấp dịch thoại tiếng Trung sang tiếng Việt cho VieNeu Cloud v4

Phân tích mã tại `0f840fe6`, đối chiếu tài liệu ngày 29/12/2026. Các mục 1–7 bên dưới ghi lại thiết kế và tiêu chí đánh giá.

## Cách dùng bản triển khai

Trong **VieNeu Cloud TTS**, bật **Chinese → Vietnamese dialogue / Vietnamese speech preparation**, nhập ghi chú xưng hô vào **Translation context** nếu có rồi bấm **Save**. Chọn nguồn tiếng Trung giản thể hoặc phồn thể, đích tiếng Việt, VieNeu và giọng đọc. Chế độ này mặc định tắt. Với video, mã nguồn phải là `zh`, `zh-cn` hoặc `zh-tw`. Chọn ngôn ngữ cụ thể nếu ứng dụng còn để `auto`.

- Video mới dùng prompt [Trung → Việt](../videotrans/prompts/zh_vi_vieneu.txt) riêng. Luồng video hiện chọn DeepSeek. Các backend dùng chung OpenAI-compatible, Gemini, llama và Bailian ngoài Qwen-MT cũng có hỗ trợ khi chạy qua luồng này. Mẫu riêng thay thế mẫu chung trong lần dịch, không ghi đè file người dùng. Backend không nhận prompt giữ cách dịch cũ.
- Nếu đã có SRT đích, ứng dụng dùng lại phụ đề và chỉ chuẩn hóa lời đọc. Để thử dịch mới mà vẫn giữ bản đã sửa, dùng thư mục đầu ra khác. Với lồng tiếng SRT/TXT tiếng Việt độc lập, chỉ có bước chuẩn hóa. Tránh bật dọn đầu ra nếu còn bản cần giữ.
- **Single narrator** dành cho video chỉ có một người kể. Với nhiều người, dùng nhận dạng người nói hoặc bảng `speakers`. Thiếu nhãn thì giữ riêng các dòng có mốc. Đọc liền theo mốc còn cần **Read neighboring subtitles together** và Faster Whisper đa ngôn ngữ cục bộ.
- **Reading preview** hiển thị cách đọc số trước khi bấm **Test**. Phần thử giọng không dùng tệp cấu hình từng video. Để thử thẻ nhập tay, chỉ nhập thẻ VieNeu hợp lệ. Nút Test gọi dịch vụ thật.
- **Use verified source sounds and project pause cues** cho phép thêm âm thanh khi đầu dòng gốc có nhãn như `（叹气）` hoặc có cấu hình theo dòng. Danh sách thẻ âm thanh lấy từ API công khai và lưu 5 phút. Không lấy được thì bỏ qua âm thanh. Nghỉ được đặt sau câu đầu tiên, chỉ áp dụng cho dòng có ít nhất hai câu. Không chèn thẻ trực tiếp vào SRT. Dòng có thẻ được tổng hợp riêng, không qua bước cắt im lặng thông thường.
- **Use local pronunciation only** tắt từ điển tài khoản cho cả hai đường API. Nếu không bật, từ điển tài khoản vẫn có thể xử lý tiếp sau quy tắc cục bộ. AI Refine là tùy chọn riêng có thể làm tăng chi phí.

### Cấu hình từng video

Không cần tệp để dùng mặc định. Với `tap01.mp4`, `tap01.srt` hoặc `tap01.txt`, đặt `tap01.vieneu.json` cạnh **tệp đầu vào**. Ví dụ dưới đây giả định dòng 2 có hai câu, đủ chỗ nghỉ. Thay khóa `VOICE_ID` bằng ID giọng đã đo hoặc bỏ `rates`.

```json
{
  "notes": "A là chị của B. A xưng chị, gọi B là em. B xưng em, gọi A là chị.",
  "speakers": {"1": "A", "2": "A", "3": "B"},
  "names": {"张伟": "Trương Vĩ", "張偉": "Trương Vĩ"},
  "pronunciation": {"AI": "ây ai"},
  "cues": {"2": "[0.3]", "3": "[thở dài]"},
  "narration": false,
  "rates": {"VOICE_ID": 4.5},
  "shorten": false
}
```

Khóa dòng tính theo thứ tự phụ đề từ 1. Kiểm tra lại sau khi tách hoặc xóa dòng. Ghi chú, bảng tên và nhãn người nói đi vào ngữ cảnh dịch. Quy tắc phát âm phân biệt chữ hoa và chữ thường, chỉ áp dụng cho lời đọc. Không lưu khóa API trong tệp. Dữ liệu ghi chú trong cửa sổ được dùng chung cho các video, nên đặt thông tin nhân vật riêng ở tệp dự án.

Báo cáo `tap01.vieneu-timing.json` trong thư mục đầu ra lưu số tiếng ước lượng, khung thời gian, độ dài WAV trước và sau căn chỉnh nếu có, và cờ vượt khung trên 10%. Không ghi lời thoại vào báo cáo. Trường `rates` lấy trung vị khi có ít nhất 5 đoạn đủ dài ở 1× cho một giọng. Có thể sao chép các tốc độ đã kiểm tra vào cấu hình dự án sau. Không tự áp tốc độ đo được lên video khác.

Khi có `rates`, prompt nhận ngân sách số tiếng theo giọng từng dòng. Bật `shorten` để thử thêm tối đa một lượt LLM cho lô vượt ngân sách hơn 10% trong lần dịch mới. Có thể tăng chi phí. Chỉ nhận thay đổi ở dòng dài nếu ngắn hơn và qua kiểm tra số, từ khóa và tên đã khai báo. Cần duyệt nghĩa vì kiểm tra tự động không thể xác nhận mọi sắc thái. Không tự thay đổi tốc độ giọng.

### Phạm vi kiểm tra

[Bộ 60 tình huống](vieneu-zh-vi-cases.tsv) dùng dấu `|` để chỉ ranh giới dòng. Đây là bản dịch tham khảo để kiểm thử và tổ chức nghe A/B. Các lựa chọn xưng hô giả định đúng vai trong từng ví dụ. Chạy `python -m pytest -q tests/test_vieneu_chunks.py tests/test_vieneu_dialogue.py` để kiểm tra offline. Chưa đo chất lượng nghe trên video thực. Việc đối chiếu số tự động tập trung vào chữ số Ả Rập và đơn vị rõ nghĩa. Số bằng Hán tự, tiếng lóng, ngày tháng, mã sản phẩm, tên riêng và quan hệ chưa rõ vẫn cần kiểm tra theo cảnh.

---


## 1. Quyết định ưu tiên

Phạm vi chính là tiếng Trung phổ thông, gồm phụ đề giản thể và phồn thể, đầu ra tiếng Việt cho VieNeu v4. Chưa biết thể loại video nên dùng văn nói hiện đại trung tính làm mặc định thử nghiệm. Tiếng Quảng Đông (`yue`) cần bộ ví dụ và đánh giá riêng. Chữ phồn thể tự nó không xác định phương ngữ.

**Dịch theo lượt thoại, giữ mốc phụ đề, dựng lời đọc riêng trước khi tổng hợp.** Làm cho nhân vật nói đúng ý, đúng quan hệ và đúng nhịp trước khi thử thêm hiệu ứng. Mốc xuống dòng của phụ đề có thể nằm giữa một cụm từ. Nếu cho máy diễn một lần ngập ngừng ở mỗi mốc đó, cả câu sẽ đứt đoạn.

Ví dụ hai dòng của cùng một người nói với em mình khi vừa gặp lại, cách nhau 50 ms.

| Dòng | Gốc | Phụ đề đích |
|---|---|---|
| 41 | 我还以为 | Anh cứ tưởng |
| 42 | 你不来了。 | em không đến. |

Không thêm dấu ba chấm ở chỗ xuống dòng. Gửi một lần `Anh cứ tưởng em không đến.` khi đủ điều kiện đọc liền. Nếu nhân vật thực sự nghẹn lời, giữ `Anh cứ tưởng… em không đến.` và nghe so sánh. Nếu có khoảng lặng rõ trên timeline, giữ hai lượt riêng và để timeline tạo khoảng lặng. Không vừa chèn thẻ nghỉ vừa giữ cùng khoảng trống. Chỉ dùng “anh/em” khi đã biết quan hệ.

### Một điểm cần thay đổi so với kế hoạch ban đầu

Bảo toàn ID và thời gian từng dòng vẫn cần thiết. Nhưng khóa từng cụm từ vào đúng dòng nguồn có thể làm sai trật tự tiếng Việt. Ví dụ cụm định ngữ đứng trước danh từ trong tiếng Trung.

| Dòng | Nguồn | Dịch cứng theo dòng | Bản đề xuất |
|---|---|---|---|
| 51 | 这是我昨天 | Đây là tôi hôm qua | Đây là cuốn sách |
| 52 | 在书店买的书。 | mua ở hiệu sách. | tôi mua ở hiệu sách hôm qua. |

Trong ví dụ này, cho phép đưa “cuốn sách” lên trước khi hai dòng liên tiếp cùng người, cùng một câu và không phụ thuộc thời điểm tiết lộ trên hình. Dịch trọn câu, chia lại tại ranh giới cụm nghĩa theo thời lượng từng dòng. Gửi VieNeu `Đây là cuốn sách tôi mua ở hiệu sách hôm qua.` nếu có thể căn lại audio. Mỗi dòng vẫn có lời và giữ mốc. Không chuyển ý qua lượt đáp, chỗ ngắt có chủ đích, cảnh mới hoặc điểm hé lộ bất ngờ. Khi chưa chắc về biên, giữ ánh xạ cũ và đánh dấu duyệt.

## 2. Những gì mã hiện có đang làm

| Điểm kiểm tra | Hiện trạng và tác động |
|---|---|
| [Mã ngôn ngữ](../videotrans/translator/_lang_utils.py) và [bảng ánh xạ](../videotrans/configure/_languages_dict.py) | Repo xử lý `zh` như `zh-cn`, có `zh-tw` riêng. Runner chuyển nguồn thành mã từng nhà cung cấp như `ZH-HANS` hoặc `Simplified Chinese`. BaseTrans chỉ có `common_target_code`. Cần lưu mã nguồn chung trước khi chuyển đổi. File `language_prompts/zh-cn.txt` áp dụng cho **đích** tiếng Trung. |
| [Nhận dạng](../videotrans/recognition/_base.py) và [phân biệt người nói](../videotrans/task/_stage_diariz.py) | Có tùy chọn `zh_hant_s`. Kiểm tra bản chữ thực đến bước dịch, giữ nguyên nguồn để tra tên. [Hàng đợi video](../videotrans/task/job.py) chạy phân biệt người nói trước dịch nhưng có thể bỏ qua hoặc lỗi. Nhãn người nói chưa xác định người nghe. |
| [Bước dịch](../videotrans/task/_stage_translate.py) và [runner](../videotrans/translator/_runner.py) | Có SRT đích hợp lệ thì bỏ qua dịch. Lệnh dịch chưa nhận nhà cung cấp TTS. Sửa riêng prompt sẽ bỏ sót SRT có sẵn và tác vụ chỉ lồng tiếng. |
| [BaseTrans](../videotrans/translator/_base.py) | Hai đường dịch theo dòng đánh số từ 0 hoặc theo SRT. Có tối đa 3 dòng nguồn trước và sau mỗi lô. Dạng dòng không chuyển thời lượng vào nội dung dịch. Khóa cache có prompt nhưng chưa có ngữ cảnh thực của lô. |
| [Hướng dẫn tiếng Việt](../videotrans/prompts/language_prompts/vi.txt), [mẫu SRT](../videotrans/prompts/srt/chatgpt.txt), [chế độ rút gọn](../videotrans/prompts/fragment/last_prompt.txt) | Đã hướng tới khẩu ngữ. Mẫu SRT ChatGPT và Gemini buộc thêm dấu ba chấm ở biên câu và minh họa lại quy tắc đó. Khi bật `ultimate_mini`, độ ngắn được ưu tiên rất cao. Chỉ nối thêm vài câu vào vi.txt dễ tạo chỉ dẫn mâu thuẫn và ảnh hưởng các TTS khác. |
| [Kiểm tra phụ đề](../videotrans/task/_base.py) | `check_target_sub` trả ngay khi số dòng bằng nhau. Đảo ID hoặc sai mốc vẫn có thể lọt. Đường dịch theo dòng có thể đệm chuỗi rỗng, còn bước đọc bỏ qua dòng rỗng. |
| [Video](../videotrans/task/_stage_dubbing.py) và [lồng tiếng độc lập](../videotrans/task/dubbing.py) | Có hai nơi xây hàng đợi. Trong luồng video, việc gọt dấu ở SRT đích sau TTS không sửa được văn bản đã gửi. Phải xử lý trên bản sao trước khi tính cache và chia nhóm. |
| [Chia nhóm](../videotrans/tts/_vieneu_chunks.py) và [tổng hợp](../videotrans/tts/_vieneu.py) | Hiện chuẩn hóa NFC và khoảng trắng. Dòng có thời gian chỉ đọc liền khi có model căn chỉnh cục bộ, cùng giọng, số dòng liên tiếp, khoảng cách 0–300 ms, giới hạn nhóm 500 ký tự và 25 giây cùng điều kiện kết câu. Văn bản tự do có ngưỡng gom 3.000 ký tự. Whisper tiếng Việt phải khớp toàn bộ chuỗi từ và biên đủ tin cậy, nếu không sẽ gọi lại từng dòng. Cùng giọng có thể gồm hai nhân vật khác nhau. |
| [Hậu xử lý](../videotrans/configure/base.py) | Cấu hình xóa im lặng có thể làm mất nhịp nghỉ. Phải nghe cả file cuối sau căn tốc độ và ghép video. |

## 3. VieNeu thực sự nhận gì?

- [Cloud API](https://docs.vieneu.io/docs/cloud-api/overview) và [endpoint tương thích OpenAI](https://docs.vieneu.io/docs/cloud-api/openai-compatible) nhận văn bản. Với v4, `instructions` và `emotion: storytelling` không điều khiển diễn xuất. Không gửi chỉ dẫn sân khấu, Markdown, SSML hay tên nhân vật vào lời đọc.
- [Danh sách thẻ công khai](https://api.vieneu.io/api/v1/emotion-tags) khi kiểm tra trả về `styles=[]` và 5 thẻ chuẩn gồm `[cười]`, `[thở dài]`, `[hắng giọng]`, `[ừm]`, `[shh]`. Đây là âm thanh cụ thể. Không dùng `[buồn]`, `[tức giận]` hay `[suỵt]`. Chỉ cho phép thẻ đã xác nhận, cập nhật danh sách có cache, tắt tự chèn nếu không xác minh được.
- [Hướng dẫn ngắt nghỉ và phát âm](https://docs.vieneu.io/docs/guides/pauses-speed-pronunciation) mô tả `[0.3]` là nghỉ 0,3 giây, tối đa 10 giây mỗi thẻ. Xuống dòng và dấu ba chấm không đảm bảo độ dài nghỉ. Tốc độ được điều chỉnh sau sinh giọng. Lấy 1× làm mốc nghe, thử khoảng nghỉ ngắn bên trong câu khi có thời gian dư. Không tự đổi tốc độ người dùng đã chọn.
- Theo [OpenAPI](https://docs.vieneu.io/openapi.json), cả hai đường có `aiRefine=false` và `applyPronunciation=true` mặc định. AI xử lý trước từ điển tài khoản, có thêm chi phí và độ trễ. Thử riêng với công thức, từ viết tắt và đoạn pha tiếng Anh. Ngưỡng 1.500 ký tự là quyết định chuyển đường gọi trong repo. Đặc tả công bố tối đa 50.000 ký tự cho mỗi trường văn bản của hai endpoint có xác thực. Vẫn giữ nhóm ngắn để kiểm soát nhịp và chi phí gọi lại.

## 4. Quy tắc dịch và mẫu kiểm thử nghe

Đọc trọn ý trước khi dịch từng dòng. Xác định ai nói với ai, đang hỏi thật, trách nhẹ, trấn an hay ra lệnh. Giữ từ mang trọng âm, phủ định, mức chắc chắn, con số, đơn vị và thái độ. Lược chủ ngữ đã rõ, bỏ văn phong hành chính và từ đệm thừa. Không tự thêm quan hệ, cảm xúc hoặc tiếng cười. Dùng dấu theo cú pháp và ý định. Tránh ngắt giữa số và đơn vị, tên riêng, động từ và bổ ngữ.

| Nguồn và tình huống | Phụ đề đề xuất | Văn bản cho VieNeu | Cần nghe |
|---|---|---|---|
| 你已经知道了？ Hai người bạn, bất ngờ | Cậu biết rồi à? | Cậu biết rồi à? | Câu hỏi ngắn, không biến thành lời buộc tội |
| 原来你已经知道了。 Cùng nhân vật, đã vỡ lẽ | Hóa ra cậu biết rồi. | Hóa ra cậu biết rồi. | So với câu trên để kiểm tra ngữ điệu |
| 我可没说这很安全。 Đính chính | Tôi đâu có nói là an toàn. | Tôi đâu có nói là an toàn. | Không đổi thành “Tôi nói là không an toàn” |
| 可能还得等等。 Chưa chắc chắn | Có lẽ phải đợi thôi. | Có lẽ phải đợi thôi. | Giữ mức độ phỏng đoán |
| 下降了2.5%。 Thuyết minh | Mức giảm là 2,5%. | Mức giảm là hai phẩy năm phần trăm. | Đúng giá trị, không nhầm “giảm còn” |
| 请输入代码007。 Hướng dẫn | Nhập mã 007. | Nhập mã không không bảy. | Giữ hai số không |
| 等等，听。 Có nhịp dừng trong cùng một dòng | Khoan. Nghe này. | Khoan. [0.3] Nghe này. | Thử đối chứng không thẻ, kiểm tra nghỉ cộng dồn với dấu chấm |
| （叹气）又来？ Có tiếng thở dài của người nói | Lại nữa à? | [thở dài] Lại nữa à? | Chỉ thử khi có bằng chứng, đủ thời gian và âm gốc chưa có tiếng thở |

Với hội thoại, lưu cách xưng hô theo cặp có hướng và cảnh. Ví dụ A gọi B là “em”, tự xưng “chị”, chiều ngược lại phải đổi. Không suy tuổi hay giới tính từ tên giọng. Khi thiếu dữ kiện, ưu tiên câu lược chủ ngữ tự nhiên. Với thuyết minh, giữ một ngôi kể, đặt điểm nghỉ giữa các ý, tránh rải “nha”, “nè”. Với hướng dẫn kỹ thuật, giữ nguyên thuật ngữ trên màn hình và tra cách đọc riêng. Không đoán ngày `03/04`, mã phiên bản hoặc tên viết tắt khi thiếu ngữ cảnh. Đánh dấu để duyệt.

### Quy tắc Trung → Việt cần kiểm tra trước khi gửi TTS

| Điểm khó | Ví dụ | Cách xử lý |
|---|---|---|
| Chủ ngữ ẩn | 到家了吗？ | “Về đến nhà chưa?” Không tự thêm “anh” hoặc “em”. |
| Vai xã hội | 王姐，您先坐。 | Nếu là đồng nghiệp thân quen và họ 王 được chốt là Vương, dùng “Chị Vương ngồi trước đi ạ.” Không suy ra chị ruột. |
| Tiểu từ và ý định | 你倒是说啊！ / 你说吧。 | Khi thúc giục dùng “Nói đi chứ!” Khi nhường lời dùng “Cứ nói đi.” Không gán một từ Việt cố định cho 啊, 吧, 呢 hay 了. |
| Phủ định và tình thái | 不是不想去，是去不了。 | “Muốn đi chứ, nhưng không đi được.” Giữ cả mong muốn và trở ngại. |
| Thời điểm | 他才来。 / 他还没来。 | Trong cảnh chờ người, “Anh ấy vừa mới đến.” / “Anh ấy vẫn chưa đến.” Không lược mất 才, 还没 khi rút câu. |
| Thành ngữ | 你别火上浇油了。 | “Đừng đổ thêm dầu vào lửa nữa.” Với cảnh gấp có thể chọn “Đừng làm căng thêm nữa.” |
| Câu đáp và tiếng động | 嗯，我知道了。 / （叹气） | Nếu xác nhận, dùng “Ừ, biết rồi.” Chỉ dùng thẻ ngập ngừng khi thực sự do dự. Không biến mọi 嗯 thành `[ừm]`. |
| Số lớn | 3.5万 / 1.2亿 | 35.000 / 120 triệu. Lời đọc “ba mươi lăm nghìn” / “một trăm hai mươi triệu”. Giữ đơn vị nguồn. |
| Giá và chiết khấu | 原价一百元，打八折。 | “Giá gốc một trăm tệ, giảm hai mươi phần trăm.” 八折 nghĩa là trả 80% giá gốc. Không tự quy đổi sang đồng. |
| Đơn vị và độ chính xác | 三万多 / 差不多三万 | “Hơn ba mươi nghìn” / “Khoảng ba mươi nghìn”. Không làm tròn mất sắc thái. |
| Chữ số tách dòng | 这次一共花了三 / 万块钱。 | Ghép ngữ cảnh để xác nhận ba mươi nghìn tệ trước khi chia lại câu. Không tách 三 và 万 thành hai giá trị. |

**Tên và thể loại.** Lập bảng theo dự án gồm tên gốc, biến thể giản/phồn, tên hiển thị, cách đọc đã duyệt, biệt danh và ngữ cảnh. Ví dụ `张伟` và `張偉` có thể dùng “Trương Vĩ” nếu dự án chọn âm Hán Việt. Dùng tên quen thuộc như “Bắc Kinh” cho 北京. Giữ tên thương hiệu chính thức khi cần khớp hình. Không tự đổi mọi tên sang âm Hán Việt hoặc ghép hai nhân vật chỉ vì cùng họ. Với cổ trang, chỉ dùng “bệ hạ”, “thần”, “sư huynh” khi quan hệ trong truyện xác nhận. Với video kể chuyện, tách giọng người kể khỏi lời trích dẫn. Không áp cách xưng hô của người kể cho mọi nhân vật.

**ASR và dấu câu.** Giữ bản nguồn, tạo bản so sánh riêng để tra từ điển. Dùng ngữ cảnh xử lý từ đồng âm và 他/她/它 khi có bằng chứng. Khi không chắc, lược đại từ nếu câu Việt vẫn rõ hoặc đưa vào danh sách duyệt. Đọc `，。？！、……` theo chức năng trong câu. Phân biệt `【旁白】` với lời nói, `（音乐）` với tiếng của nhân vật. Không đọc nhãn, không biến dòng chỉ có nhạc thành thoại. Kiểm tra chữ Hán còn sót trong lời đọc, kể cả sau thay từ điển. Nếu là tên chưa rõ cách đọc, yêu cầu duyệt thay vì xóa.

### Mẫu prompt cho chế độ dịch thoại

Dùng mẫu chuyên biệt thay cả phần quy tắc và ví dụ buộc nối bằng dấu ba chấm. Giữ glossary, ngữ cảnh và hợp đồng đầu ra của từng backend. Mẫu sau dành cho SRT.

```text
Dịch lời thoại tiếng Trung sang tiếng Việt để người nghe hiểu ngay trong lần nghe đầu.
Đọc các dòng lân cận để hiểu cả câu. Chỉ dịch phần INPUT.
Dùng bảng nhân vật và thuật ngữ đã cung cấp. Giữ quan hệ xưng hô theo cảnh.
Đừng đoán giới tính, người nghe hay vai vế khi chủ ngữ bị lược.
Diễn đạt ý của trợ từ và thành ngữ theo tình huống, tránh dịch từng chữ.
Giữ ý định, phủ định kép, mức chắc chắn, tên, số, đơn vị và từ chỉ xấp xỉ.
Kiểm tra 万, 亿, 折 và phân biệt mã số với số lượng. Không tự đổi tiền.
Chỉ trong nhóm SAME_SENTENCE đã xác nhận, dịch cả câu rồi phân bổ lại
cụm từ cho đúng trật tự tiếng Việt. Giữ nguyên lượt nói và thời điểm hé lộ.
Viết câu nói tự nhiên, vừa thời lượng gợi ý. Nếu quá dài, bỏ phần lặp trước.
Nếu vẫn dài, giữ ý. Không bỏ dữ kiện để chạy kịp.
Chỉ kết câu khi ý đã kết thúc. Không thêm dấu ba chấm chỉ vì hết dòng.
Không tự thêm thẻ, tiếng đệm, tên người nói hoặc giải thích.
Trả đúng một khối SRT cho mỗi khối nguồn, đúng thứ tự, số và thời gian.
Không để trống lời thoại. Ngoài nhóm đã xác nhận, mỗi dòng giữ riêng ý gốc.
```

Với dạng text, thay hai dòng quy định SRT bằng yêu cầu trả đúng một dòng `[i] bản dịch` cho mỗi chỉ số gốc, không lẫn ngữ cảnh. Truyền ngân sách thời lượng riêng theo chỉ số. Không dùng chỉ số trong lời đọc vì VieNeu có thể hiểu `[1]` là một giây nghỉ.

### Ca kiểm thử xuyên suốt

Ví dụ người em đã xác định đang báo tin cho chị. Nhóm 71–72 cùng một lượt, 73 là lời đáp. Dùng thông tin ngoài SRT để truyền `SAME_SENTENCE=[[71,72]]`, người nói và quan hệ. Không gửi các trường này sang VieNeu.

| ID | Khoảng thời gian | Nguồn | SRT đích |
|---|---|---|---|
| 71 | 0–1.600 ms | 姐，我刚才说的是 | Chị ơi, lúc nãy em nói là |
| 72 | 1.650–4.500 ms | 三万五，不是三千五。 | 35.000, chứ đâu phải 3.500. |
| 73 | 4.600–5.800 ms | 你确定吗？ | Em chắc chứ? |

Giả định ngữ cảnh đã xác nhận hai cách nói tắt về số lượng. Khi đủ điều kiện đọc liền, yêu cầu thứ nhất là “Chị ơi, lúc nãy em nói là ba mươi lăm nghìn, chứ đâu phải ba nghìn năm trăm.” Yêu cầu thứ hai là “Em chắc chứ?”. Kiểm tra cả trường hợp hai nhân vật dùng chung voice ID. Không gộp dòng 73 dù khoảng cách chỉ 100 ms. Nếu thiếu Whisper, gửi riêng ba dòng với cùng các cách đọc. Nếu số nói tắt còn mơ hồ, đánh dấu duyệt trước khi đổi thành chữ số. Các thời lượng trên dùng để kiểm thử, cần đo WAV để biết có vừa khung hay không.

## 5. Hợp đồng dữ liệu đề xuất

Giữ SRT làm nguồn hiển thị và chỉnh sửa. Sinh bản ghi nội bộ từ SRT mới nhất khi lập hàng đợi. Không yêu cầu mọi backend dịch chuyển sang JSON. Ví dụ một câu có đủ thời gian nghỉ và một con số cần đọc rõ.

```json
{
  "line": 17,
  "source_text": "等一下，代码是007。",
  "start_time": 8400,
  "end_time": 12800,
  "speaker_id": "A",
  "role": "VOICE_ID",
  "display_text": "Khoan. Mã là 007.",
  "speech_text": "Khoan. [0.3] Mã là không không bảy.",
  "alignment_text": "Khoan. Mã là không không bảy.",
  "pause_ms": 300,
  "flags": ["explicit_pause", "render_individually"]
}
```

`pause_ms` là tổng thời gian nghỉ đã mã hóa, chỉ dùng để tính thời lượng. Không chèn lần hai. `alignment_text` chứa các từ dự kiến nghe được. Giữ nguyên `text` của SRT, đọc trường `speech_text` khi gọi cả tổng hợp nhóm và tổng hợp đơn lẻ. Lấy văn bản căn chỉnh riêng khi gọi `subtitle_cuts`. Không đưa thẻ vào bộ so khớp từ. Phiên bản đầu đọc riêng dòng có thẻ âm thanh hoặc nghỉ chủ đích, tránh cắt vào tiếng thở và mất khoảng nghỉ.

Ví dụ thân yêu cầu `POST /api/v1/audio/speech` sau khi người dùng chọn cách phát âm cục bộ, thay `VOICE_ID` bằng ID giọng thật.

```json
{
  "model": "vieneu-v4",
  "voice": "VOICE_ID",
  "input": "Khoan. [0.3] Mã là không không bảy.",
  "speed": 1.0,
  "response_format": "wav",
  "aiRefine": false,
  "applyPronunciation": false
}
```

Với OpenAI SDK, đặt hai trường mở rộng trong `extra_body`. Nhánh dài `POST /api/v1/tts` dùng `text` và `voiceId`, giữ cùng thiết lập phát âm. Chế độ hiện hành giữ từ điển tài khoản. Chế độ cục bộ chỉ tắt từ điển khi người dùng chọn rõ, tránh thay hai lần. Nếu không biết phiên bản từ điển cloud, cho phép làm mới cache sau khi sửa từ điển.

## 6. Lộ trình triển khai theo thứ tự

### P0 · Đo hiện trạng và bảo vệ dữ liệu

1. Tạo bộ mẫu ở mục 7. Lưu SRT nguồn, SRT đích, văn bản thực gửi, ID giọng, cấu hình, thời lượng WAV trước và sau căn tốc độ, số lần gọi và lý do đọc lại. Dùng dữ liệu thử được phép lưu. Không ghi khóa API.
2. Thêm cờ thử nghiệm mặc định tắt. Chỉ kích hoạt mẫu dịch khi nguồn `zh`, `zh-cn` hoặc `zh-tw`, đích `vi` và `VIENEU_TTS`. Nếu `auto`, lấy mã đã nhận dạng đáng tin cậy hoặc lựa chọn rõ của người dùng. Không suy từ vài chữ Hán. SRT/TXT tiếng Việt có sẵn chỉ qua bước chuẩn hóa lời đọc khi được chọn. Khi tắt, giữ nguyên đường xử lý cũ.
3. Kiểm tra đúng ID, thứ tự, mốc và dòng thoại không rỗng trước khi ghi cache. Thử lại một lần phần lỗi với ngữ cảnh cũ. Nếu vẫn sai, báo dòng cần sửa, không âm thầm bỏ câu hoặc đọc nguyên ngoại ngữ. Kiểm tra trước khi parser đánh lại số dòng.

**Hoàn thành khi** bắt được cả lỗi đảo hai dòng mà tổng số dòng vẫn đúng và có bản đo nền tái lập được.

### P1 · Cải thiện bản dịch và lời đọc trong một lượt dịch chính

1. Thêm `common_source_code` vào BaseTrans, lấy mã trước khi ánh xạ provider. Truyền cấu hình từ `_stage_translate.py` qua `translator/_runner.py` tới `_base.py`. Chọn mẫu riêng theo SRT/text cho backend có hỗ trợ prompt. Không ghi đè mẫu tự chỉnh. Khi bật `ultimate_mini`, dùng quy tắc rút gọn giữ nghĩa trong mẫu mới, không ghép thêm chỉ thị ưu tiên độ ngắn tuyệt đối. Backend dịch máy thông thường vẫn dùng được bộ chuẩn hóa sau dịch.
2. Trước chia lô, xác định nhóm `SAME_SENTENCE` theo ID nguồn, người nói, khoảng cách và cú pháp. Dùng mốc 300 ms hiện có làm giới hạn thử nghiệm, không dùng khoảng cách làm bằng chứng duy nhất. Chuyển biên lô để không chẻ nhóm. Với dạng text, ánh xạ ID sang chỉ số cục bộ. Truyền nhóm và quan hệ dưới dạng ngữ cảnh riêng. Giữ bảng tên, quan hệ đã duyệt xuyên lô. So số và nghĩa trên toàn nhóm, kiểm tra ID và thời gian từng dòng. Khi nhóm sai, thử lại cả nhóm. Không ép ghép nếu không có bằng chứng cùng người.
3. Tạo `videotrans/tts/_vieneu_speech.py` với hàm thuần nhận dòng, hàng xóm, vai và từ điển. Chuẩn hóa NFC, khoảng trắng, bỏ markup trình bày đã nhận dạng, phân biệt nhãn người nói với nội dung thật. Bảo vệ mã, số, đơn vị trước khi xử lý dấu. Không dùng regex xóa mọi nội dung trong ngoặc. Chuyển số theo loại dữ liệu rồi kiểm tra ngược giá trị. Không tự phát thẻ từ số thứ tự, tham chiếu như `[2]` hoặc chú thích âm nền.
4. Dùng chung hàm cho hai đường lồng tiếng trước khi băm tên file và gọi `prepare_queue`. Với SRT nhập ngoài, mặc định giữ nguyên lời người dùng, chỉ chuẩn hóa cách đọc đã chọn. Không xóa đại trà dấu ba chấm có sẵn. Chỉ nối biên chắc chắn là cùng câu, cùng người nói. Tách nhóm khi đổi người dù trùng voice ID, đổi cảnh, chồng lời hoặc không chắc về lượt nói. Giữ điều kiện Whisper hiện có.
5. Cache dịch thêm mã nguồn chung, nhóm câu, bảng tên, phiên bản mẫu, ngữ cảnh trước/sau, quan hệ và ngân sách thực gửi. Cache WAV thêm văn bản đọc cuối, văn bản căn, phiên bản quy tắc, lựa chọn từ điển, giọng, tốc độ, thẻ và nhóm. Sửa SRT phải làm mới nhóm liên quan. Cho phép dịch lại rõ ràng khi có SRT cũ, không tự ghi đè bản đã duyệt.

**Hoàn thành khi** ví dụ mục 4 qua test, phụ đề không lộ thẻ hay phiên âm, đọc lẻ và nhóm dùng đúng lời, các provider khác không đổi.

### P2 · Khớp thời lượng theo từng giọng

- Không suy độ dài lời Việt từ số chữ Hán. Ví dụ `1.2亿` khi đọc thành “một trăm hai mươi triệu” có năm tiếng. Dùng thời lượng gốc cho lượt dịch đầu, tính lại sau chuẩn hóa tiếng Việt trên từng dòng và cả nhóm.
- Đo tốc độ trung vị từ các WAV cùng giọng ở 1×, phân theo hội thoại và kể chuyện. Đếm gần đúng âm tiết tiếng Việt bằng tiếng cách nhau bởi khoảng trắng sau khi mở rộng số, bỏ thẻ và dấu. Từ ngoại ngữ cần cách đọc đã biết hoặc đánh dấu độ tin cậy thấp.
- Ước lượng số tiếng cho phép bằng `floor(max(0, end_ms - start_ms - pause_ms) / 1000 × tiếng_mỗi_giây)`. Dùng tốc độ đo trên câu tương tự đã bao gồm ngắt tự nhiên, chỉ trừ nghỉ tường minh một lần. Ví dụ minh họa 3 giây, nghỉ 0,3 giây, tốc độ đo giả định 4,5 tiếng/giây cho khoảng 12 tiếng. Không áp một tốc độ cho mọi giọng.
- Khi chưa đủ mẫu, chỉ cảnh báo. Khi dự báo quá dài, thử bỏ chỗ lặp, đổi cấu trúc, rồi mới đề nghị viết lại một lần cho dòng lỗi. So lại với nguồn và phụ đề, bảo toàn dữ kiện. Không tự viết lại SRT người dùng đã sửa. Nếu vẫn quá dài, đánh dấu duyệt và giữ cơ chế căn hiện có. Không đồng thời tăng tốc ở API và hậu kỳ để bù cùng một sai số.
- Đo lại WAV thật. Nếu ASR trả chữ số thay cho chữ viết, chỉ so sánh theo chuẩn hóa xác định được và giữ ánh xạ từ về timestamp gốc. Không nới lỏng cắt khi biên không chắc chắn.

**Hoàn thành khi** giảm số dòng phải tăng tốc mạnh mà vẫn qua kiểm tra nghĩa và không tăng chi phí gọi lại ngoài ngân sách đã chọn.

### P3 · Thử nhịp nghỉ và âm thanh biểu cảm

Bật riêng từng tùy chọn sau khi P1 ổn định. Thử nghỉ 0,2–0,4 giây ở chuyển ý có khoảng trống, ưu tiên lời kể. Đây là dải thử nghiệm. Với thoại có mốc, mặc định không tự thêm. Chỉ chèn âm thanh khi có chỉ dẫn nguồn đáng tin hoặc người biên tập chọn. Kiểm tra cờ xóa im lặng trên nhánh xuất WAV, giữ khoảng nghỉ đã duyệt. Thử `aiRefine` riêng trên nhóm khó phát âm. Cho nghe trước, xem lời đọc, bỏ thẻ và tạo lại từng nhóm.

## 7. Đánh giá và điều kiện phát hành

**Bộ thử đề xuất** gồm 60 đoạn nguồn Trung, mỗi nhóm 10 đoạn gồm xưng hô nhiều người, đảo trật tự qua biên dòng, phủ định và trợ từ, tên riêng và thành ngữ, số và đơn vị, lỗi ASR và ngập ngừng. Lấy mẫu theo thể loại video thực tế. Thêm biến thể giản/phồn cùng nội dung để kiểm tra tính nhất quán. Chạy lại cùng đoạn ở hai kích thước lô để bắt lỗi đổi vai và đứt câu. Mỗi đoạn giữ đủ ngữ cảnh. Chạy với ít nhất hai giọng dự kiến sử dụng. Chọn trước một tập giữ lại để đánh giá sau khi chỉnh quy tắc.

| So sánh | Chỉ thay đổi | Câu hỏi |
|---|---|---|
| A → B | Hiện trạng → mẫu dịch thoại | Người nghe có tin đây là lời nhân vật nói không? |
| B → C | Thêm chuẩn hóa cách đọc và nối câu | Tên, số và nhịp qua biên SRT có tốt hơn không? |
| C → D | Thêm giới hạn theo giọng | Có bớt dồn chữ mà vẫn đủ ý không? |
| D → E | Từng thẻ nghỉ hoặc âm thanh ở đoạn phù hợp | Có tự nhiên hơn hay diễn quá mức? |
| D → F | Chỉ bật AI Refine trên nhóm khó | Lợi ích phát âm có bù chi phí, độ trễ và lỗi căn từ không? |

Giữ nguyên voice ID, âm lượng cảm nhận, tốc độ và hậu kỳ trong mỗi cặp. Xáo thứ tự, giấu nhãn, cho ít nhất ba người Việt nghe cả audio riêng lẫn video cuối. Ghi lựa chọn A/B/hòa và điểm 1–5 về tự nhiên, đúng sắc thái, rõ lời, khớp hình. Người thông thạo Trung và Việt đối chiếu riêng nghĩa, phủ định, số và xưng hô. Báo cáo theo giọng và thể loại, tính tỷ lệ thắng trên toàn bộ lượt kể cả hòa, ghi riêng tỷ lệ hòa.

**Ngưỡng nghiệm thu đề xuất, chưa phải kết quả đo**

- Không mất, đảo dòng hoặc sai mốc trong bộ thử. Không đổi xưng hô vô cớ khi thay biên lô, không đọc nhãn nhân vật, không còn chữ Hán chưa xử lý trong lời gửi VieNeu. Không phát sinh lỗi nghiêm trọng về nghĩa, tên, phủ định, số hay đơn vị. Không có thẻ kỹ thuật bị đọc thành tiếng hoặc lọt vào SRT.
- Bản chọn được ưu tiên ít nhất 60% lượt so với A trên tập giữ lại. Không giảm điểm khớp hình trung bình. Xem lại riêng các nhóm bị giảm điểm trước khi bật mặc định.
- Theo dõi tỷ lệ đọc lại từng dòng, tỷ lệ WAV dài hơn khung trên 10%, hệ số tăng tốc p95, chi phí và thời gian trên mỗi phút thành phẩm. Nếu tỷ lệ đọc lại tăng, kiểm tra văn bản căn và từ điển trước khi mở rộng nhóm.
- Mở rộng [test hiện có](../tests/test_vieneu_chunks.py) và thêm test cho hai kiểu prompt, cache đổi theo ngữ cảnh, hai người cùng voice ID, sửa SRT, ký hiệu ngoặc, mốc 1.500/1.501 ký tự, hai payload, thiếu Whisper và mất kết nối danh sách thẻ. Dùng API giả trong CI. Chỉ chạy nghe thật với tập mẫu và hạn mức đã chọn.

**Phạm vi bản đầu** gồm P0 và P1. Đưa P2 và P3 vào sau khi có dữ liệu nghe. Nếu kết quả kém, tắt cờ để quay về luồng cũ, giữ nguyên SRT đã duyệt.
