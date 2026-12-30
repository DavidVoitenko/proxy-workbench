---
layout: guide
lang: vi
title: "VPN miễn phí cho Smart TV và TV box"
description: "Cài Workbench VPN trực tiếp trên Android TV, Google TV và Fire TV (Fire OS 8+), cùng các lựa chọn thực tế cho Samsung, LG và Apple TV."
entrance: open
order: 65
---

# VPN miễn phí cho Smart TV và TV box

[English](free-vpn-tv.md)

Trên Android TV, Google TV (Android 10+) và Fire TV (Fire OS 8+), bạn có thể cài trực tiếp **Workbench VPN** lên TV miễn phí, không cần tài khoản. Trên Samsung (Tizen), LG (webOS), Apple TV (tvOS) và Roku, ứng dụng không thể cài được, vì vậy hãy dùng phản chiếu màn hình qua HDMI, bộ định tuyến hoặc các cách khác bên dưới.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.vi.html">Tải Proxy Workbench</a></p>

## Cách cài đặt trên Android TV, Google TV hoặc Fire TV

1. Kiểm tra hệ điều hành của TV trong **Cài đặt → Giới thiệu** (Settings → About) ([hướng dẫn theo hãng](tv-brands.vi.md)). Bạn cần Android 10 trở lên, hoặc Fire OS 8 trở lên ([hướng dẫn Fire TV](fire-tv.vi.md)).
2. Chép tệp APK (`android-arm64.apk`, hoặc `android-armv7.apk` nếu bị từ chối) lên TV bằng trình duyệt TV/Downloader từ [trang tải xuống](https://proxyworkbench.com/download.vi.html), USB, hoặc **Chia sẻ qua Wi-Fi** từ điện thoại Android ([chi tiết](android-tv.vi.md)).
3. Mở khóa tùy chọn nhà phát triển (nhấn OK 7 lần vào mục Số bản dựng/tên thiết bị) rồi cho phép cài ứng dụng không rõ nguồn gốc cho trình duyệt, Downloader hoặc trình quản lý tệp.
4. Cài đặt và mở **Workbench VPN**. Con trỏ nằm sẵn ở **Kết nối**: nhấn **OK**, chọn **Đã hiểu, kết nối** hoặc **Không dùng máy chủ của người khác**, rồi xác nhận hộp thoại VPN của Android.
5. Sau đó tắt quyền cài ứng dụng không rõ nguồn gốc. Dùng **Thêm → Tự bật** nếu bạn muốn VPN luôn bật sau khi khởi động lại.

Máy chủ miễn phí do người lạ vận hành và có thể bị ngắt khi đang xem video: đừng đăng nhập tài khoản quan trọng qua đó ([Có an toàn không?](is-it-safe.vi.md)). Để xem ổn định hằng ngày, [máy chủ của riêng bạn](own-server.vi.md) hoạt động tốt hơn.

## Có cài được ứng dụng lên Samsung, LG hoặc Apple TV không?

Không. Các mẫu TV phổ thông của Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA và Titan OS không chạy được tệp APK của Android. Hãy dùng cáp HDMI hoặc phản chiếu toàn màn hình từ máy tính, bộ định tuyến với [máy chủ của riêng bạn](tv-console-router.vi.md), [cổng mạng gia đình](home-gateway.vi.md) trên Linux, hoặc ứng dụng VPN miễn phí từ App Store trên tvOS 17+ ([Samsung và LG](tv-samsung-lg.vi.md), [Apple TV](apple-tv.vi.md)).

## Tệp APK nào hợp với TV box của tôi?

Thử `android-arm64.apk` trước. Nếu TV hoặc TV box báo không tương thích, hãy cài `android-armv7.apk` từ cùng [trang tải xuống](https://proxyworkbench.com/download.vi.html#android).

## Truyền video (cast) từ trình phát trên điện thoại có dùng VPN của điện thoại không?

Thường là không. Nút cast hoặc AirPlay trong trình phát video bảo TV tự tải video trực tiếp, bỏ qua VPN trên điện thoại. Thay vào đó, hãy phản chiếu toàn bộ màn hình hoặc nối máy tính qua cáp HDMI (một số dịch vụ trả phí có thể chặn phản chiếu).

## Nếu không hoạt động

- **Không cài được tệp APK.** Kiểm tra xem TV có chạy Android 10 trở lên không và thử tệp `android-armv7.apk`.
- **Không hiện hộp thoại VPN của Android.** Một số TV box đã bỏ hộp thoại VPN hệ thống. Hãy dùng cáp HDMI hoặc bộ định tuyến thay thế.
- **TV mất mạng sau khi ngừng chia sẻ proxy thủ công.** Tắt proxy thủ công trong cài đặt mạng của TV.
- **Video bị giật hoặc dừng trên máy chủ miễn phí.** Đổi sang quốc gia khác hoặc dùng [máy chủ của riêng bạn](own-server.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
