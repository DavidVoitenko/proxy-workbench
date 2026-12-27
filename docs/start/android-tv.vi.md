---
layout: guide
lang: vi
title: "Android TV, Google TV, đầu thu TV, Apple TV, Samsung và LG"
description: "Cài ứng dụng lên Android TV, Google TV và Fire TV, và xem cách dùng trên Apple TV, Samsung và LG."
entrance: open
order: 20
---

# Android TV, Google TV, đầu thu TV, Apple TV, Samsung và LG

[English](android-tv.md)

Trên Android TV, Google TV, đầu thu TV và Fire TV (nơi cài được tệp APK), bạn có thể cài ứng dụng trực tiếp lên TV. Với TV không chạy Android và Apple TV, hãy dùng bộ định tuyến, phản chiếu toàn bộ màn hình, cáp HDMI hoặc cài đặt proxy nếu máy có hỗ trợ.

Chưa rõ TV nhà bạn chạy hệ điều hành nào? Xem [Cách nào phù hợp với TV của tôi](tv-brands.vi.md). Với Fire TV Stick, xem [Fire TV](fire-tv.vi.md) (cần Fire OS 8 trở lên). Với Tizen và webOS, xem [Samsung và LG](tv-samsung-lg.vi.md).

**Nút cần nhấn: Kết nối**

## Trên Android TV, Google TV, đầu thu TV hoặc Fire TV

Cần Android 10 trở lên. Chọn tệp `android-arm64.apk`. Nếu TV từ chối, hãy lấy `android-armv7.apk`. Xem [nên chọn tệp nào](../phone/personal-vpn-android.md#which-file-to-take).

### Cách chép APK vào TV

- **Qua trình duyệt hoặc ứng dụng Downloader trên TV.** Mở trình duyệt hoặc ứng dụng Downloader trên TV, vào [trang tải xuống](https://proxyworkbench.com/download.vi.html) rồi tải APK Android.
- **Bằng USB.** Tải APK trên máy tính, chép vào USB, cắm USB vào TV rồi mở tệp bằng trình quản lý tệp.
- **Từ điện thoại Android bằng Chia sẻ qua Wi-Fi.** Trên điện thoại, mở **Workbench VPN**, chạm **Thêm → Chia sẻ ứng dụng → Không mở được GitHub? → Chia sẻ qua Wi-Fi**. Trên trình duyệt TV hoặc Downloader cùng mạng Wi-Fi, mở địa chỉ hiện trên điện thoại, nhập mã số rồi tải APK ngay cả khi không có Internet.

### Cho phép cài đặt và kết nối bằng điều khiển từ xa

Tên các mục trong menu có thể khác đôi chút giữa các phiên bản hệ thống.

- Trên Android TV và Google TV, mở Settings → System → About (trên Android TV cũ: Settings → Device Preferences → About), chọn dòng Android TV OS build (hoặc Build) rồi nhấn OK 7 lần để mở Developer options. Sau đó mở Settings → Apps → Security & restrictions (hoặc Special app access → Install unknown apps) và cho phép trình duyệt, Downloader hoặc trình quản lý tệp.
- Trên Fire TV, mở Settings → My Fire TV (hoặc Device & Software) → About, nhấn Select 7 lần vào tên thiết bị để mở Developer Options, nhấn Back, mở Developer Options rồi bật Install Unknown Apps (hoặc Apps from Unknown Sources) cho Downloader hoặc trình duyệt.

1. Cài đặt APK và mở **Workbench VPN** từ danh sách ứng dụng trên TV.
2. Một viền sáng đánh dấu mục đang được chọn. Nút lớn **Kết nối** được chọn sẵn: nhấn **OK**.
3. Dùng các phím mũi tên để chọn **Đã hiểu, kết nối** hoặc **Không dùng máy chủ của người khác**, rồi xác nhận yêu cầu quyền VPN của Android. Nút Back quay lại màn hình trước; nhấn xuống dưới hàng cuối cùng sẽ chuyển tới các tab phía dưới.
4. Sau khi cài xong, hãy tắt quyền cài ứng dụng không rõ nguồn gốc cho trình duyệt hoặc Downloader.
5. Để ứng dụng tự bật cùng TV sau khi khởi động lại, mở **Thêm → Tự bật** rồi bật Always-on VPN trong cài đặt Android.

Khi ứng dụng chạy trực tiếp trên TV, cửa hàng ứng dụng, video, tải xuống và các ứng dụng đều đi qua VPN. Các ứng dụng đã tắt trong **Thêm → Ứng dụng nào dùng VPN** sẽ đi trực tiếp. Trò chơi trực tuyến dùng UDP hoạt động khi máy chủ đã chọn hỗ trợ UDP.

Nếu không muốn cài ứng dụng, Android TV và Google TV cũng có mục proxy thủ công tại Settings → Network & Internet → mạng Wi-Fi của bạn → Proxy settings → Manual. Chia sẻ từ điện thoại hoặc máy tính theo hướng dẫn tại [TV, máy chơi game hoặc bộ định tuyến](tv-console-router.vi.md), nhưng cài ứng dụng trực tiếp vẫn tốt hơn.

## TV không chạy Android: Samsung, LG và các hãng khác

Hầu hết TV gia đình Samsung (Tizen) và LG (webOS) không có mục proxy trong menu mạng, mà chỉ có IP và DNS. Proxy thủ công chỉ xuất hiện trên một số mẫu cũ hoặc mẫu thương mại.

- **Apple TV (tvOS).** Các mẫu Apple TV phổ thông không có mục proxy thủ công trong cài đặt Wi-Fi hoặc Mạng (proxy trên tvOS chỉ đặt được qua hồ sơ cấu hình MDM hoặc Apple Configurator). Hãy dùng ứng dụng VPN miễn phí trên App Store (tvOS 17 trở lên), cổng mạng gia đình (home gateway), bộ định tuyến, phản chiếu toàn màn hình qua AirPlay hoặc cáp HDMI. Xem [Apple TV qua VPN](apple-tv.vi.md).
- **Nếu TV có mục cài đặt proxy.** Chia sẻ VPN từ điện thoại Android (**Thêm → Chia sẻ VPN**) hoặc từ máy tính (**All ways and settings** (Tất cả cách và cài đặt) → **Connect a phone, a TV, a console or a router** (Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến) → **TV and console** (TV và máy chơi game)). Nhập địa chỉ và cổng vào menu proxy của TV, để trống tên đăng nhập và mật khẩu rồi chạm **Cho phép**. Qua proxy, cửa hàng ứng dụng, video và nội dung tải xuống đi qua VPN (chỉ TCP); trò chơi trực tuyến dùng UDP và ứng dụng bỏ qua proxy TV sẽ đi vòng ngoài. Khi ngừng chia sẻ, hãy tắt proxy trên TV để TV có Internet trở lại.
- **Cáp HDMI hoặc phản chiếu toàn màn hình.** Nối máy tính đang chạy Proxy Workbench vào TV bằng cáp HDMI rồi mở video trên máy tính. Nút cast hoặc AirPlay bên trong trình phát video không có tác dụng vì TV tự tải video và bỏ qua VPN. Thay vào đó hãy phản chiếu toàn bộ màn hình (một số dịch vụ trả phí cấm phản chiếu).
- **Cổng mạng gia đình trên Linux.** Nếu bạn có máy tính Linux luôn bật, nối dây cáp Ethernet với bộ định tuyến và chạy Docker, bạn có thể chạy [VPN cho cả nhà](home-gateway.vi.md) rồi chỉ cần nhập IP, Gateway và DNS trên TV Samsung, LG hoặc Apple TV mà không đụng tới bộ định tuyến.
- **Bộ định tuyến.** Bộ định tuyến có WireGuard hoặc OpenClash cùng [máy chủ riêng của bạn](i-have-a-key.vi.md) hoạt động cả khi máy tính đã tắt. Xem [TV, máy chơi game hoặc bộ định tuyến](tv-console-router.vi.md).

## Nếu không hoạt động

- **Không cài được APK.** Hãy thử `android-armv7.apk` và kiểm tra thiết bị có chạy Android 10 trở lên không.
- **Đầu thu TV không hiện hộp thoại quyền VPN của Android.** Một số đầu thu bỏ mất hộp thoại này, và ứng dụng sẽ báo điều đó. Hãy dùng cáp HDMI hoặc bộ định tuyến thay thế.
- **TV Samsung, LG hoặc Apple TV không có menu proxy.** Điều đó là bình thường với các mẫu Tizen, webOS và tvOS phổ thông. Hãy dùng bộ định tuyến, phản chiếu toàn màn hình hoặc cáp HDMI.
- **TV mất Internet sau khi ngừng chia sẻ.** Tắt proxy thủ công trong cài đặt mạng của TV.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
