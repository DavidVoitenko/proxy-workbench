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

Điện thoại có ứng dụng miễn phí riêng là Workbench VPN. Không cần máy tính hay tài khoản. Ứng dụng dành cho điện thoại chạy Android 10 trở lên.

**Nút cần chạm: Kết nối**

## Cách sử dụng

1. Trên điện thoại, mở [trang tải xuống](https://davidvoitenko.github.io/proxy-workbench/download.html) rồi chạm vào tệp Android `.apk`. Chỉ tải tệp ở đó, đừng tải từ tin nhắn.
2. Mở tệp. Android sẽ hỏi trình duyệt có được phép cài ứng dụng không. Hãy cho phép rồi chạm **Cài đặt**.
3. Mở **Workbench VPN**, chạm **Bắt đầu**, sau đó chạm **Kết nối** rồi **Đã hiểu, kết nối**. Để không dùng máy chủ miễn phí, chạm **Không dùng máy chủ**.
4. Android cảnh báo rằng ứng dụng có thể theo dõi lưu lượng mạng. Android cảnh báo như vậy với mọi ứng dụng VPN vì toàn bộ lưu lượng đều đi qua ứng dụng đó. Chủ sở hữu máy chủ miễn phí có thể thấy bạn mở những trang web nào. Nếu bạn đồng ý, hãy chấp nhận cảnh báo.
5. Khi thấy **Đã kết nối**, hãy mở trang web trước đây không mở được.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN trên điện thoại: trạng thái Đã kết nối, quốc gia và tốc độ" width="260">

**Điều cần biết.** Máy chủ miễn phí thuộc về người lạ, chủ máy chủ có thể thấy bạn mở những trang web nào. Dùng để xem trang web và video thì được, nhưng nên tránh dùng cho mật khẩu và ngân hàng. Khi ứng dụng dùng cách không qua máy chủ, nhà mạng vẫn thấy bạn mở những trang web nào.

## Các chức năng khác của ứng dụng

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Trang Quốc gia: Nhanh nhất và danh sách, các thanh cho biết tốc độ phản hồi của từng quốc gia" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Trang Máy chủ hoặc proxy của tôi có nút Kiểm tra và kết nối" width="260"></p>

- **Quốc gia khác.** Chạm **Quốc gia** ở dưới cùng rồi chọn quốc gia. Ban đầu ứng dụng chọn **Nhanh nhất**. [Tìm hiểu thêm](choose-country.vi.md)
- **Máy chủ này có tốt không.** Chạm **Tốc độ và địa chỉ**, sau đó chạm **Kiểm tra**. [Ý nghĩa các mục](check-connection.md)
- **Trang web nào mở được qua máy chủ này.** Chạm **Tốc độ và địa chỉ**, sau đó chạm **Trang web nào mở được**. Ứng dụng kiểm tra YouTube, Telegram, Instagram, các dịch vụ AI và những dịch vụ khác. Chạm dịch vụ nào không mở được để ứng dụng tìm máy chủ có thể mở dịch vụ đó.
- **Mạng chỉ mở các trang được phép.** Chạm **Thêm**, sau đó chạm **Mạng bị hạn chế**. Ứng dụng cho biết mạng hiện tại có bị giới hạn như vậy không và danh sách máy chủ dự phòng đã sẵn sàng chưa. [Tìm hiểu thêm](allowed-sites-only.vi.md)
- **Loại trừ ngân hàng.** Chạm **Thêm**, sau đó chạm **Ứng dụng nào dùng VPN** rồi tắt VPN cho ứng dụng ngân hàng trong danh sách.
- **Trò chơi và cuộc gọi.** Chạm **Thêm**, sau đó chạm **Trò chơi và cuộc gọi**. Bạn sẽ thấy thời gian phản hồi của máy chủ cho cuộc gọi và trò chơi, có thể tìm máy chủ có độ trễ thấp hơn và chỉ cho trò chơi đã chọn dùng VPN. VPN hiếm khi giảm ping, nhưng có ích khi trò chơi hoặc máy chủ của trò chơi bị chặn.
- **Proxy của bạn.** Chạm **Thêm**, sau đó chạm **Máy chủ của tôi**. Dán dòng thông tin do người bán gửi rồi chạm **Kiểm tra và kết nối**. [Tìm hiểu thêm](own-proxy.md)
- **ChatGPT và các dịch vụ AI khác.** Chạm **Thêm**, sau đó chạm **Dành cho dịch vụ AI**. Chọn dịch vụ cần dùng để ứng dụng tìm máy chủ mà các dịch vụ đó chấp nhận. [Tìm hiểu thêm](ai-services.md)
- **Tự bật.** Chạm **Thêm**, sau đó chạm **Tự bật**. Trang này hướng dẫn hai bước trong phần cài đặt Android.
- **Tạm dừng và tự tắt.** Khi đã kết nối, chạm **Tạm dừng** để tắt VPN trong 5 phút, 15 phút hoặc 1 giờ rồi tự bật lại, hoặc chọn **Tắt sau 1 giờ**.
- **Nút trong thông báo.** Khi đã kết nối, thông báo có các nút **Ngắt kết nối**, **Máy chủ khác** và **Tạm dừng** (15 phút).
- **Tiện ích trên màn hình chính.** Thêm nút 2x1 bằng cách vào **Thêm → Tự bật → Thêm nút vào màn hình chính** để xem trạng thái và bật hoặc tắt VPN.
- **Quốc gia gần đây.** Trên trang chính, chạm một trong ba lá cờ quốc gia gần đây nhất để kết nối với quốc gia đó. Nhấn giữ lá cờ để xóa.
- **Chia sẻ ứng dụng với người ở gần.** Chạm **Thêm**, sau đó chạm **Chia sẻ ứng dụng**. Điện thoại kia cần có Internet để mở mã. Nếu không có Internet, hãy dùng **Chia sẻ qua Wi-Fi** hoặc **Gửi dưới dạng tệp**.
- **Luôn ẩn địa chỉ.** Chạm **Thêm**, sau đó chạm **Trang web nào dùng VPN** rồi bật **Luôn ẩn địa chỉ của tôi**. Khi đó, trang web chỉ mở qua máy chủ. Nếu Android tự đóng ứng dụng, trang web sẽ lại thấy địa chỉ của bạn. Bật **Chặn kết nối khi không có VPN** trong phần cài đặt VPN của Android để ngăn việc đó.
- **Cập nhật phiên bản mới.** Ứng dụng tự cập nhật. Đôi khi Android yêu cầu bạn xác nhận. Mọi tùy chọn liên quan nằm trong **Thêm → Cập nhật**.
- **Proxy miễn phí cho ứng dụng khác.** Chạm **Thêm**, sau đó chạm **Proxy miễn phí**. [Tìm hiểu thêm](find-free-proxies.md#on-an-android-phone)
- **Ngôn ngữ.** Ứng dụng có 18 ngôn ngữ và dùng ngôn ngữ của điện thoại. **Thêm → Ngôn ngữ** chỉ đổi ngôn ngữ trong ứng dụng.

**Sau khi cài đặt.** Tắt lại quyền ở bước 2: trong phần cài đặt điện thoại, tìm “ứng dụng không rõ nguồn gốc”, chọn trình duyệt rồi tắt quyền cài đặt.

**Ứng dụng có thể làm gì.** Camera: chỉ dùng để quét mã và Android sẽ hỏi trước. Cài ứng dụng: chỉ cài bản cập nhật của chính ứng dụng. Ứng dụng không yêu cầu quyền truy cập danh bạ, vị trí, tệp hay tin nhắn.

## Nếu không hoạt động

- **Điện thoại cảnh báo về tệp.** Cảnh báo “Nhà phát triển không xác định” thường xuất hiện với ứng dụng bên ngoài cửa hàng. Nếu điện thoại báo có vi-rút hoặc ứng dụng độc hại, hãy dừng lại và đừng tắt tính năng bảo vệ.
- **Không cài được tệp.** Trong phần cài đặt, mở **Giới thiệu về điện thoại** và kiểm tra xem điện thoại có Android 10 trở lên không.
- **“Chưa kết nối được”.** Chạm **Thử lại**. Nếu có nút **Chọn mạng khác**, hãy thử nút đó.
- **Một trang web không mở được.** Chạm **Thêm**, sau đó chạm **Trang web không mở được?** rồi nhập địa chỉ trang web.
- **Một VPN khác đang bật.** Android chỉ cho phép dùng một VPN. Hãy tắt VPN kia.
- **Chỉ mở được một vài trang web, chẳng hạn trang ngân hàng.** Đọc [Mạng chỉ mở các trang được phép](allowed-sites-only.vi.md).

## Dành cho người có kinh nghiệm

- **Tự đổi địa chỉ.** Trong **Thêm → Dành cho người có kinh nghiệm → Tự đổi địa chỉ**, chọn chu kỳ 10, 30 hoặc 60 phút. Ứng dụng tìm một máy chủ khác bên cạnh kết nối hiện tại và chỉ chuyển sang khi máy chủ đó hoạt động.
- **Máy chủ của bạn.** Trường trong **Thêm → Máy chủ hoặc proxy của tôi** cũng nhận liên kết, chẳng hạn `vless://…`. [Máy chủ của bạn](i-have-a-key.md)
- **Máy chủ của bạn từ máy tính.** Trên máy tính, chạm **Tất cả cách kết nối và cài đặt**, sau đó chạm **Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến**, chọn **Android** rồi hướng camera vào mã để tải ứng dụng. Chạm **Ứng dụng đã được cài đặt**. Quét mã tiếp theo có chứa máy chủ của bạn ngay trong ứng dụng: **Thêm → Máy chủ hoặc proxy của tôi → Quét mã QR**.

Có gì không hoạt động? Hãy hỏi AI hoặc [viết cho dự án](https://github.com/DavidVoitenko/proxy-workbench/discussions).
