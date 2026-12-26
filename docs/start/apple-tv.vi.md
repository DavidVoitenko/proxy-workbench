---
layout: guide
lang: vi
title: "Apple TV qua VPN"
description: "Cài đặt VPN trên Apple TV (tvOS 17 trở lên) bằng ứng dụng miễn phí trên App Store cho máy chủ của riêng bạn, hoặc dùng cổng mạng gia đình Linux không cần cài ứng dụng."
entrance: open
order: 20.8
---

# Apple TV qua VPN

[English](apple-tv.md)

Ứng dụng của chúng tôi không chạy trên Apple TV. Bạn có hai cách chính: cài một ứng dụng VPN miễn phí của bên thứ ba trên Apple TV (tvOS 17 trở lên) để thêm máy chủ riêng hoặc danh sách công khai của chúng tôi, hoặc chạy [cổng mạng gia đình](home-gateway.vi.md) trên máy tính Linux có dây mạng mà không cần cài gì lên Apple TV.

## 1. Ứng dụng miễn phí trên App Store cho Apple TV (tvOS 17 trở lên)

Từ [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes), Apple TV HD và Apple TV 4K hỗ trợ ứng dụng VPN gốc. Các ứng dụng khách sau miễn phí trên App Store và không có mua trong ứng dụng (đã kiểm tra trên cửa hàng Mỹ; do bên ngoài dự án phát triển, và việc có tải được hay không tùy quốc gia tài khoản Apple của bạn):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), nhà phát triển Supernova Nebula LLC, tvOS 17.0 trở lên).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), nhà phát triển Flyfrog LLC, tvOS 17.6 trở lên).

Các bước thực hiện:

1. Mở App Store trên Apple TV rồi cài **Karing** hoặc **Happ - Proxy Utility for TV**. Kiểm tra tên nhà phát triển để tránh cài nhầm ứng dụng giả mạo.
2. Chuẩn bị liên kết cho [máy chủ của riêng bạn](i-have-a-key.vi.md), hoặc sao chép liên kết danh sách quốc gia từ [trang máy chủ](https://proxyworkbench.com/servers.vi.html).
3. Làm theo màn hình nhập liên kết trong ứng dụng (từ điện thoại hoặc địa chỉ web) để thêm liên kết vào Apple TV.
4. Bắt đầu kết nối và cho phép yêu cầu VPN của tvOS.

Máy chủ miễn phí trong danh sách công khai thuộc về người lạ, họ có thể thấy bạn mở trang web nào: đừng đăng nhập tài khoản quan trọng hoặc ngân hàng qua các máy chủ này ([An toàn đến mức nào?](is-it-safe.vi.md)).

## 2. Cổng mạng gia đình trên Linux (không cài ứng dụng trên Apple TV)

Cách này dùng được trên mọi mẫu Apple TV, kể cả mẫu cũ, mà không cần thay đổi bộ định tuyến. Bạn cần một máy tính Linux luôn bật, nối dây cáp Ethernet với bộ định tuyến và chạy Docker. Trước tiên hãy xem [cách này có phù hợp với tôi không](home-gateway.vi.md#cách-này-có-hợp-với-tôi-không).

1. Khởi chạy container và chạy lệnh `steps` trong hướng dẫn [VPN cho cả nhà](home-gateway.vi.md#cài-đặt).
2. Trên Apple TV, mở **Cài đặt → Mạng** (Settings → Network) rồi chọn kết nối **Wi-Fi** hoặc **Ethernet**.
3. Mở **Định cấu hình IP** (Configure IP), chọn **Thủ công** (Manual), rồi nhập địa chỉ IP thiết bị, mặt nạ mạng con (subnet mask) và bộ định tuyến (địa chỉ container) do lệnh `steps` hiển thị.
4. Mở **Định cấu hình DNS** (Configure DNS), chọn **Thủ công** (Manual) rồi nhập địa chỉ container.
5. Tắt IPv6 trong cài đặt bộ định tuyến để lưu lượng mạng không đi vòng qua cổng chỉ dùng IPv4 ([kiểm tra IPv6](home-gateway.vi.md#kiểm-tra-ipv6)).

Để đưa Apple TV về mạng bình thường, chuyển **Định cấu hình IP** và **Định cấu hình DNS** về **Tự động** (Automatic).

## Các cách khác

- **Phản chiếu toàn màn hình bằng AirPlay:** bật VPN trên Mac, iPhone hoặc iPad rồi phản chiếu toàn bộ màn hình sang Apple TV ([Apple AirPlay](https://support.apple.com/en-us/102661)). Nút AirPlay bên trong trình phát video sẽ bỏ qua VPN vì Apple TV tự tải video.
- **Cáp HDMI hoặc bộ định tuyến:** nối máy tính bằng cáp HDMI, hoặc thiết lập [bộ định tuyến với máy chủ của riêng bạn](tv-console-router.vi.md#dành-cho-người-có-kinh-nghiệm-bộ-định-tuyến).

Các mẫu Apple TV phổ thông không có mục proxy thủ công trong cài đặt Wi-Fi; proxy thủ công trên tvOS cần hồ sơ cấu hình MDM.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
