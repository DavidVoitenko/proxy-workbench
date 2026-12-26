---
layout: guide
lang: vi
title: "Mở trang web bị chặn trên điện thoại Android"
description: "Cài một ứng dụng rồi chạm một nút. Không cần máy tính hay tài khoản."
entrance: open
order: 2
---

# Mở trang web bị chặn trên điện thoại Android

[English](phone-android.md)

Điện thoại có ứng dụng miễn phí riêng là Workbench VPN. Không cần máy tính hay tài khoản. Ứng dụng dành cho điện thoại và [máy tính bảng](tablet.vi.md) chạy Android 10 trở lên.

**Nút cần chạm: Kết nối**

## Cách sử dụng

1. Trên điện thoại, mở [trang tải xuống](https://proxyworkbench.com/download.vi.html) rồi chạm vào tệp Android `.apk`. Chỉ tải tệp ở đó, đừng tải từ tin nhắn. Tệp chính (`ARM64`) dùng được cho hầu hết điện thoại. Không cài được? Xem [cách xử lý](#does-not-install).
2. Mở tệp. Android sẽ hỏi trình duyệt có được phép cài ứng dụng không. Hãy cho phép rồi chạm **Cài đặt**.
3. Mở **Workbench VPN**, chạm **Bắt đầu**, rồi chạm **Kết nối**. Ứng dụng sẽ thông báo về máy chủ của người lạ: chạm **Đã hiểu, kết nối**. Nếu không muốn các trang web của bạn đi qua những máy chủ đó, hãy chạm **Không dùng máy chủ của người khác**.
4. Android cảnh báo rằng ứng dụng có thể theo dõi lưu lượng mạng. Android cảnh báo như vậy với mọi ứng dụng VPN vì toàn bộ lưu lượng đều đi qua ứng dụng đó. Chủ sở hữu máy chủ miễn phí có thể thấy bạn mở những trang web nào. Nếu bạn đồng ý, hãy chấp nhận cảnh báo.
5. Khi thấy **Đã kết nối**, hãy mở trang web trước đây không mở được.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN trên điện thoại: trạng thái Đã kết nối, quốc gia và tốc độ" width="260">

**Điều cần biết.** Máy chủ miễn phí thuộc về người lạ, chủ máy chủ có thể thấy bạn mở những trang web nào. Dùng để xem trang web và video thì được, nhưng nên tránh dùng cho mật khẩu và ngân hàng. Khi ứng dụng dùng cách không qua máy chủ, nhà mạng vẫn thấy bạn mở những trang web nào.

## Các chức năng khác của ứng dụng

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Trang Quốc gia: Nhanh nhất và danh sách, các thanh cho biết tốc độ phản hồi của từng quốc gia" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Trang Máy chủ hoặc proxy của tôi có nút Kiểm tra và kết nối" width="260"></p>

- **Quốc gia khác.** Chạm **Quốc gia** ở dưới cùng rồi chọn quốc gia. Ban đầu ứng dụng chọn **Nhanh nhất**. [Tìm hiểu thêm](choose-country.vi.md)
- **Mục đích.** Chạm **Dùng cho: mọi việc** bên dưới quốc gia trên màn hình chính rồi chọn **Mọi việc**, **Video** (ưu tiên máy chủ nhanh hơn), **Cuộc gọi** (giọng nói ổn định), **Trò chơi** (phản hồi nhanh nhất) hoặc **AI** (các dịch vụ trong **Dành cho dịch vụ AI**). Ứng dụng so sánh một số máy chủ. Khi dùng dữ liệu di động, bạn cần chạm để bắt đầu kiểm tra tốc độ cho video, tối đa 1 MB mỗi máy chủ. Lựa chọn vẫn được giữ khi ứng dụng đổi máy chủ. Nếu không có máy chủ phù hợp, ứng dụng vẫn kết nối như thường lệ và báo cho bạn biết.
- **Máy chủ này có tốt không.** Chạm **Thêm → Tốc độ và địa chỉ**, sau đó chạm **Kiểm tra**. [Ý nghĩa các mục](check-connection.vi.md)
- **Trang web nào mở được qua máy chủ này.** Chạm **Thêm**, sau đó chạm **Trang web nào mở được**. Ứng dụng kiểm tra YouTube, Telegram, Instagram, các dịch vụ AI và những dịch vụ khác. Chạm dịch vụ nào không mở được để ứng dụng tìm máy chủ có thể mở dịch vụ đó.
- **Bảo vệ.** Chạm **Thêm**, sau đó chạm **Bảo vệ**. Chọn **Tiêu chuẩn** (một máy chủ), **Kín** (một máy chủ có Cloudflare WARP ở phía sau, để chủ máy chủ không thấy các trang bạn mở và Cloudflare không thấy địa chỉ của bạn) hoặc **Hai lớp** (hai máy chủ ở hai quốc gia). [Tìm hiểu thêm](../vpn/double-protection.md)
- **Mạng chỉ mở các trang được phép.** Chạm **Thêm**, sau đó chạm **Mạng bị hạn chế**. Ứng dụng cho biết mạng hiện tại có bị giới hạn như vậy không và danh sách máy chủ dự phòng đã sẵn sàng chưa. [Tìm hiểu thêm](allowed-sites-only.vi.md)
- **Chia sẻ VPN với TV hoặc máy chơi game.** Khi đã kết nối qua máy chủ, chạm **Chia sẻ VPN cho TV** trên màn hình chính (hoặc **Thêm**, sau đó **Chia sẻ VPN**) để chia sẻ VPN của điện thoại qua Wi-Fi hoặc điểm phát sóng với PlayStation, Switch, laptop, máy tính bảng hoặc TV có mục cài đặt proxy. [Vì sao điểm phát sóng thông thường bỏ qua VPN](android-hotspot-vpn.vi.md) · [Tìm hiểu thêm](tv-console-router.vi.md)
- **Loại trừ ngân hàng.** Chạm **Thêm**, sau đó chạm **Ứng dụng nào dùng VPN** rồi tắt VPN cho ứng dụng ngân hàng trong danh sách. Tất cả ứng dụng trên điện thoại đều có ở đó và ô tìm kiếm giúp tìm theo tên.
- **Android Auto, tin nhắn, cuộc gọi Wi-Fi và thanh toán.** Các tính năng này thường bị lỗi khi bật VPN. Sau khi kết nối, màn hình chính sẽ hỏi một lần xem có cho chúng đi ngoài VPN không: chạm **Cho đi ngoài VPN**. Với chế độ **Chỉ trang bị chặn**, chúng tự động đi ngoài VPN. [Chi tiết cụ thể và thời điểm](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **Trò chơi và cuộc gọi.** Chạm **Thêm**, sau đó chạm **Trò chơi và cuộc gọi**. Bạn sẽ thấy thời gian phản hồi và số gói tin bị mất cho cuộc gọi và trò chơi, có thể tìm máy chủ có độ trễ thấp hơn và ít mất gói hơn, rồi chỉ cho trò chơi đã chọn dùng VPN. VPN hiếm khi giảm ping, nhưng có ích khi trò chơi hoặc máy chủ của trò chơi bị chặn.
- **Proxy của bạn.** Chạm **Thêm**, sau đó chạm **Proxy của tôi**. Dán dòng thông tin do người bán gửi rồi chạm **Kiểm tra và kết nối**. [Tìm hiểu thêm](own-proxy.vi.md)
- **ChatGPT và các dịch vụ AI khác.** Chạm **Thêm**, sau đó chạm **Dành cho dịch vụ AI**. Chọn dịch vụ cần dùng để ứng dụng tìm máy chủ mà các dịch vụ đó chấp nhận. [Tìm hiểu thêm](ai-services.vi.md)
- **Tự bật.** Chạm **Thêm**, sau đó chạm **Tự bật**. Trang này hướng dẫn ba bước trong phần cài đặt Android.
- **Tự bật khi dùng Wi-Fi lạ.** Trong **Thêm → Tự bật → Tự bật khi dùng Wi-Fi lạ** (mặc định tắt), VPN tự kết nối trên mọi mạng Wi-Fi chưa được đánh dấu **Đây là mạng ở nhà**, dùng quốc gia, mức bảo vệ và các trang web bạn đã chọn lần gần nhất. Mạng di động có công tắc riêng. Mạng được nhận diện mà không cần quyền vị trí hoặc tên Wi-Fi, vì vậy hãy đánh dấu lại **Đây là mạng ở nhà** nếu bạn đổi bộ định tuyến. VPN bị bạn tắt thủ công sẽ giữ trạng thái tắt cho đến khi mạng thay đổi; Wi-Fi có trang đăng nhập sẽ chờ bạn đăng nhập. Khi ứng dụng đóng, VPN luôn bật của Android đáng tin cậy hơn; nếu không bị giới hạn pin, ứng dụng cũng có thể chạy nền, còn nếu Android chặn thì sẽ hiện thông báo có một nút **Kết nối**.
- **Tạm dừng và tự tắt.** Khi đã kết nối, chạm **Tạm dừng** để tắt VPN trong 5 phút, 15 phút hoặc 1 giờ rồi tự bật lại, hoặc chọn **Tắt sau 1 giờ**.
- **Nút trong thông báo.** Khi đã kết nối, thông báo có các nút **Ngắt kết nối**, **Máy chủ khác** và **Tạm dừng** (15 phút). Khi điện thoại bị khóa, cần nhập mã PIN hoặc dùng vân tay để chọn **Ngắt kết nối** hoặc **Tạm dừng** (Android 12 trở lên).
- **Tiện ích trên màn hình chính.** Thêm nút 2x1 bằng cách vào **Thêm → Tự bật → Thêm nút vào màn hình chính** để xem trạng thái và bật hoặc tắt VPN.
- **Quốc gia gần đây.** Trên trang chính, chạm một trong ba lá cờ quốc gia gần đây nhất để kết nối với quốc gia đó. Nhấn giữ lá cờ để xóa.
- **Chia sẻ ứng dụng với người ở gần.** Chạm **Thêm**, sau đó chạm **Chia sẻ ứng dụng**. Điện thoại kia cần có Internet để mở mã. Nếu không có Internet, hãy chạm vào **Không mở được GitHub?** trên cùng trang, rồi chạm vào **Chia sẻ qua Wi-Fi** hoặc **Gửi dưới dạng tệp**.
- **Chuyển sang điện thoại khác.** Chạm **Thêm**, sau đó chạm **Chuyển sang điện thoại khác** (hoặc chạm **Tôi đã có ứng dụng này** ở trang đầu khi cài mới). Xem hướng dẫn bên dưới.
- **Luôn ẩn địa chỉ.** Chạm **Thêm → Dành cho người có kinh nghiệm → Trang web nào dùng VPN**, rồi bật **Luôn ẩn địa chỉ của tôi**. Khi đó, trang web chỉ mở qua máy chủ. Nếu Android tự đóng ứng dụng, trang web sẽ lại thấy địa chỉ của bạn. Bật **Chặn kết nối khi không có VPN** trong phần cài đặt VPN của Android để ngăn việc đó.
- **Mọi thứ ổn chứ.** Chạm **Thêm → Trợ giúp → Mọi thứ ổn chứ** để kiểm tra điện thoại, mạng và ứng dụng chỉ bằng một lần chạm, rồi sao chép báo cáo không có dữ liệu cá nhân. [Tìm hiểu thêm](it-does-not-work.vi.md#mọi-thứ-ổn-chứ)
- **Cập nhật phiên bản mới.** Ứng dụng tự cập nhật. Đôi khi Android yêu cầu bạn xác nhận. Mọi tùy chọn liên quan nằm trong **Thêm → Dành cho người có kinh nghiệm → Cập nhật** (và **Thêm → Cập nhật** khi có bản cập nhật).
- **Proxy miễn phí cho ứng dụng khác.** Chạm **Thêm**, sau đó chạm **Proxy miễn phí**. [Tìm hiểu thêm](find-free-proxies.vi.md#trên-điện-thoại-android)
- **Ứng dụng kín đáo.** Trong **Thêm → Ứng dụng kín đáo**, bạn có thể chọn biểu tượng và tên trung tính trên màn hình chính (Máy tính, Ghi chú, Thời tiết hoặc Đồng hồ), bật khóa bằng mã PIN, hình vẽ, vân tay hoặc khuôn mặt của điện thoại, hoặc chạm **Xóa tất cả** để xóa dữ liệu đã lưu và đóng ứng dụng. Android vẫn hiển thị tên thật trong phần cài đặt Android, biểu tượng VPN trên thanh trạng thái khi đang kết nối và thông báo hệ thống bắt buộc của Android.
- **Ngôn ngữ.** Ứng dụng có 24 ngôn ngữ và dùng ngôn ngữ của điện thoại. **Thêm → Ngôn ngữ và giao diện** chỉ đổi ngôn ngữ trong ứng dụng.

**Sau khi cài đặt.** Tắt lại quyền ở bước 2: trong phần cài đặt điện thoại, tìm “ứng dụng không rõ nguồn gốc”, chọn trình duyệt rồi tắt quyền cài đặt.

**Ứng dụng có thể làm gì.** Camera: chỉ dùng để quét mã và Android sẽ hỏi trước. Khóa điện thoại: chỉ dùng khi bạn bật khóa ứng dụng. Cài ứng dụng: chỉ cài bản cập nhật của chính ứng dụng. Ứng dụng không yêu cầu quyền truy cập danh bạ, vị trí, tệp hay tin nhắn.

## Chuyển sang điện thoại khác

Chỉ với một bước, bạn có thể chuyển máy chủ riêng cùng tên, quốc gia và mức bảo vệ đã chọn, máy chủ đã đánh dấu sao hoặc ẩn, quy tắc ứng dụng và trang web, lịch đổi máy chủ, ngôn ngữ và giao diện. Danh sách công khai, kết quả kiểm tra, nhật ký và đăng ký thiết bị (kể cả Cloudflare) vẫn ở điện thoại cũ.

1. Trên điện thoại cũ, mở **Thêm → Chuyển sang điện thoại khác** (cũng có trong **Thêm → Trợ giúp**), chạm **Gửi từ điện thoại này**, rồi chọn **Mã trên màn hình**, **Tệp** hoặc **Qua Wi-Fi khi không có mạng**. Ứng dụng tạo một cụm từ dùng một lần và chỉ hiển thị cụm từ đó một lần.
2. Trên điện thoại mới, chạm **Tôi đã có ứng dụng này** ở trang đầu (hoặc mở **Thêm → Chuyển sang điện thoại khác → Chuyển sang điện thoại này**), rồi quét mã hoặc mở tệp và nhập cụm từ.
3. Đọc nội dung sẽ được chuyển, rồi chọn **Thay thế mọi thứ trên điện thoại này** hoặc **Thêm vào nội dung hiện có**. Sau khi chuyển, VPN không tự kết nối.

Không bao giờ gửi tệp cùng với cụm từ. Ứng dụng cũ trên điện thoại sẽ từ chối mã chuyển mới hơn một cách lịch sự. Bạn cũng có thể mở cùng tệp `.pwopen` trong chương trình máy tính: chương trình nhập các máy chủ riêng và bỏ qua cài đặt điện thoại mà không báo lỗi.

<a id="does-not-install"></a>

## Không cài được tệp

Hãy xem điện thoại báo gì.

- **“Đã xảy ra sự cố khi phân tích cú pháp gói”.** Thường là do điện thoại quá cũ. Mở **Cài đặt**, rồi mở **Giới thiệu về điện thoại**: cần Android 10 trở lên. Ứng dụng không chạy trên bản cũ hơn, nhưng điện thoại có thể [đi qua máy tính](tv-console-router.vi.md). Nếu phiên bản Android phù hợp thì tệp chưa tải xong: hãy xóa tệp và tải lại.
- **“Chưa cài đặt được ứng dụng do ứng dụng không tương thích với điện thoại của bạn”.** Đây không phải tệp đúng. Trên [trang tải xuống](https://proxyworkbench.com/download.vi.html#android), chạm nút lớn: tệp đó dùng được cho hầu hết điện thoại. Nếu tệp đó vẫn không cài được, và điện thoại đã cũ hoặc là TV box, hãy mở các tệp khác bên dưới nút rồi chọn `ARMv7`. Chromebook hoặc trình giả lập cần `x86-64`.
- **“Chưa cài đặt được ứng dụng do gói xung đột với một gói hiện có”.** Trên điện thoại đã có Workbench VPN từ nơi khác. Hãy gỡ bỏ nó rồi cài tệp từ trang của chúng tôi.
- **Điện thoại Samsung không cho cài đặt hoặc cập nhật.** Tính năng bảo vệ Auto Blocker đang chặn. Mở **Cài đặt**, rồi **Bảo mật và riêng tư**, rồi **Auto Blocker**. Tắt nó đi, cài ứng dụng, rồi bật lại.
- **Điện thoại báo nguồn này không được phép cài ứng dụng.** Chạm **Cài đặt** trong thông báo đó rồi cho phép trình duyệt cài ứng dụng. Xong việc hãy thu hồi quyền này.
- **Điện thoại bắt chờ hoặc chặn ứng dụng từ ngoài cửa hàng.** Bạn có thể [cài đặt trên điện thoại qua cáp](#by-cable) từ Proxy Workbench trên máy tính qua USB.
- **Không đủ dung lượng.** Giải phóng ít nhất 200 MB.

Không cách nào hiệu quả? [Hãy viết cho chúng tôi](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose): kiểu điện thoại, phiên bản Android và dòng chữ trên màn hình.

<a id="by-cable"></a>

## Cài đặt trên điện thoại qua cáp

Google đã triển khai [Android Developer Verification](https://developer.android.com/developer-verification) (triển khai ban đầu vào năm 2026 ở một số khu vực, mở rộng toàn cầu vào năm 2027). Khi Android yêu cầu xác minh tệp `.apk` từ bên ngoài Google Play, bạn có hai lựa chọn:

1. Nếu Android cung cấp quy trình cài đặt nâng cao cho ứng dụng chưa xác minh, hãy hoàn tất thiết lập một lần trong Tùy chọn nhà phát triển (bao gồm thời gian chờ) rồi cài tệp `.apk` từ trang tải xuống của chúng tôi. Luôn kiểm tra mã SHA-256 ở đó và không bao giờ tắt cảnh báo phần mềm độc hại.
2. Để cài qua cáp USB từ máy tính mà không phải chờ, hãy làm theo các bước dưới đây. Google vẫn giữ nguyên khả năng cài đặt qua USB bằng `adb`.

Trong Proxy Workbench trên máy tính, mở **All ways and settings → Phone and other devices → Android phone** (Tất cả cách và cài đặt → Điện thoại và thiết bị khác → Điện thoại Android), rồi nhấn **Install on the phone by cable** (Cài đặt trên điện thoại qua cáp). Thẻ sẽ theo dõi điện thoại và hiển thị bạn đang ở bước nào.

1. **Kết nối điện thoại bằng cáp.** Dùng cáp USB có truyền dữ liệu, không phải cáp chỉ để sạc.
2. **Bật gỡ lỗi USB.**
   - **Android:** **Cài đặt → Giới thiệu về điện thoại** → chạm **Số bản dựng** 7 lần → quay lại **Cài đặt → Hệ thống → Tùy chọn nhà phát triển** → bật **Gỡ lỗi USB**.
   - **Samsung:** **Cài đặt → Giới thiệu về điện thoại → Thông tin phần mềm** → chạm **Số bản dựng** 7 lần, rồi **Tùy chọn nhà phát triển → Gỡ lỗi USB** (tắt **Auto Blocker** trong **Bảo mật và riêng tư** nếu Samsung chặn cài đặt).
   - **Xiaomi:** **Cài đặt → Giới thiệu về điện thoại** → chạm **Phiên bản HĐH** 7 lần, rồi **Cài đặt bổ sung → Tùy chọn nhà phát triển** → bật **Gỡ lỗi USB** và **Cài đặt qua USB**.
3. **Cho phép máy tính này trên điện thoại.** Mở khóa màn hình và chạm **Cho phép** khi điện thoại hỏi về gỡ lỗi USB.
4. **Nhấn Install (Cài đặt).** Chương trình hỏi điện thoại loại bộ xử lý, chỉ tải tệp APK phát hành tương ứng sau khi bạn nhấn nút, rồi kiểm tra cả mã SHA-256 lẫn chứng chỉ ký của dự án.

Nếu máy tính chưa có Android Platform Tools (`adb`), thẻ sẽ hiển thị liên kết chính thức của Google ([developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools)). Tải tệp ZIP, giải nén vào thư mục **Downloads** (Tải xuống) sao cho thư mục `platform-tools` nằm bên trong đó, rồi nhấn **Check again** (Kiểm tra lại) (hoặc đặt `platform-tools` vào thư mục Android SDK tiêu chuẩn: `%USERPROFILE%\AppData\Local\Android\Sdk\` trên Windows, `~/Library/Android/sdk/` trên macOS, `~/Android/Sdk/` trên Linux). Chương trình không bao giờ tải ngầm `adb`.

Điện thoại cần chạy Android 10 trở lên. Nếu đã cài sẵn phiên bản tương đương hoặc mới hơn, thẻ sẽ thông báo. Bản cài do người khác ký không bao giờ bị gỡ tự động. Sau khi ứng dụng cài xong và mở được trên điện thoại, hãy tắt lại **Gỡ lỗi USB** trong **Tùy chọn nhà phát triển**.

## Nếu không hoạt động

- **Điện thoại cảnh báo về tệp.** Cảnh báo “Nhà phát triển không xác định” thường xuất hiện với ứng dụng bên ngoài cửa hàng. Nếu điện thoại báo có vi-rút hoặc ứng dụng độc hại, hãy dừng lại và đừng tắt tính năng bảo vệ.
- **“Chưa kết nối được”.** Chạm **Thử lại**. Nếu có nút **Chọn mạng khác**, hãy thử nút đó.
- **Một trang web không mở được.** Chạm **Thêm**, sau đó chạm **Trang web không mở được?** rồi nhập địa chỉ trang web.
- **Một VPN khác đang bật.** Android chỉ cho phép dùng một VPN. Hãy tắt VPN kia.
- **Android Auto không khởi động, hoặc tin nhắn RCS và cuộc gọi Wi-Fi không đến.** Chạm **Thêm**, sau đó **Ứng dụng nào dùng VPN**, rồi tắt **Android Auto** hoặc **SMS, trò chuyện RCS và cuộc gọi Wi-Fi** ở phía trên danh sách. [Tìm hiểu thêm](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **PayPal, eBay hoặc ngân hàng yêu cầu xác minh thêm hoặc khóa tài khoản.** Đừng đăng nhập các dịch vụ đó qua máy chủ miễn phí. Hãy bật [**Ngân hàng, thanh toán và tài khoản người bán**](../phone/phone-extras.md#banks-payments-and-seller-accounts), khi đó các trang web này sẽ đi ngoài VPN.
- **Không thấy một ứng dụng trong danh sách.** Bật **Hiện ứng dụng hệ thống** ở phía trên danh sách hoặc nhập tên ứng dụng. [Tìm hiểu thêm](../phone/phone-extras.md#an-app-is-not-in-the-list)
- **Chỉ mở được một vài trang web, chẳng hạn trang ngân hàng.** Đọc [Mạng chỉ mở các trang được phép](allowed-sites-only.vi.md).

## Dành cho người có kinh nghiệm

- **Tự đổi địa chỉ.** Trong **Thêm → Dành cho người có kinh nghiệm → Tự đổi địa chỉ**, chọn chu kỳ 10, 30 hoặc 60 phút. Ứng dụng tìm một máy chủ khác bên cạnh kết nối hiện tại và chỉ chuyển sang khi máy chủ đó hoạt động.
- **Máy chủ của bạn.** Trường trong **Thêm → Proxy của tôi** cũng nhận liên kết, chẳng hạn `vless://…`. [Máy chủ của bạn](i-have-a-key.vi.md)
- **Máy chủ của bạn từ máy tính.** Trên máy tính, chạm **All ways and settings** (Tất cả cách và cài đặt), sau đó chạm **Connect a phone, a TV, a console or a router** (Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến), chọn **Android** rồi hướng camera vào mã để tải ứng dụng. Chạm **The app is installed** (Ứng dụng đã được cài đặt). Quét mã tiếp theo có chứa máy chủ của bạn ngay trong ứng dụng: **Thêm → Proxy của tôi → Quét mã QR**.

Có điều gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
