---
layout: guide
lang: vi
title: "Chia sẻ VPN từ điện thoại sang điện thoại khác hoặc máy tính"
description: "Chia sẻ VPN trên Android sang điện thoại thứ hai, qua cáp USB hoặc dưới dạng proxy, cùng ba cách dùng được với iPhone."
entrance: open
order: 2.25
---

# Chia sẻ VPN từ điện thoại sang điện thoại khác hoặc máy tính

[English](share-from-phone.md)

Bạn đang bật VPN trên điện thoại và muốn chia sẻ sang điện thoại thứ hai hoặc máy tính, hoặc đã thử chia sẻ từ iPhone nhưng không được.

**Chia sẻ VPN** (trên Android)

## Điện thoại thứ hai từ Android

1. Trên điện thoại Android thứ nhất, kết nối Workbench VPN qua một máy chủ. Chế độ bỏ qua trực tiếp không chia sẻ được.
2. Bật điểm phát sóng trên điện thoại, hoặc kết nối cả hai điện thoại vào cùng một mạng Wi-Fi (không dùng Wi-Fi khách).
3. Mở **Thêm → Chia sẻ VPN** rồi chạm **Bật chia sẻ**. Một mã QR, **Địa chỉ** và **Cổng** (thường là `8899`) sẽ hiện ra.
4. Trên điện thoại thứ hai, quét mã QR:
   - Android có Workbench VPN: chạm **Kết nối qua điện thoại này**. Mọi ứng dụng đều đi qua điện thoại thứ nhất, kể cả cuộc gọi và trò chơi qua UDP nếu máy chủ hỗ trợ UDP.
   - iPhone: mở trang cài đặt, sao chép địa chỉ `/proxy.pac`, rồi mở Cài đặt → Wi-Fi → i → Định cấu hình proxy → Tự động và dán vào ô URL (hoặc nhập **Địa chỉ** và **Cổng** thủ công).
   - Android chưa cài ứng dụng: mở cài đặt của mạng Wi-Fi này, chọn proxy thủ công rồi nhập **Địa chỉ** và **Cổng**.
5. Khi điện thoại thứ hai mở một trang web qua proxy, chạm **Có, cho phép** trên điện thoại Android thứ nhất.

## Máy tính qua cáp USB hoặc dưới dạng proxy từ Android

[Điểm phát sóng và chia sẻ kết nối qua USB](https://support.google.com/android/answer/9059108) thông thường trên Android bỏ qua các ứng dụng VPN ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Hãy dùng **Chia sẻ VPN** thay thế:

1. Kết nối Workbench VPN qua một máy chủ trên điện thoại Android.
2. Khi dùng cáp USB (Windows, Linux, hoặc macOS nếu hỗ trợ USB Ethernet), hãy nối cáp dữ liệu và bật chia sẻ kết nối qua USB trong cài đặt mạng Android trước. Khi dùng không dây, hãy bật điểm phát sóng hoặc dùng cùng mạng Wi-Fi.
3. Mở **Thêm → Chia sẻ VPN** rồi chạm **Bật chia sẻ**. Ứng dụng sẽ hiện **Địa chỉ**, **Cổng** nội bộ (thường là `8899`) và liên kết `/proxy.pac`.
4. Trên máy tính, đặt URL `/proxy.pac` đó hoặc cấu hình thủ công HTTP/HTTPS với **Địa chỉ** và **Cổng** (để trống tên đăng nhập và mật khẩu): Windows (Cài đặt → Mạng và Internet → Proxy), macOS (Cài đặt hệ thống → Mạng → Chi tiết → Proxy), cài đặt mạng Linux, hoặc một chương trình riêng lẻ.
5. Mở bất kỳ trang web nào trên máy tính rồi chạm **Có, cho phép** trên điện thoại Android.

Chỉ những ứng dụng dùng proxy mới gửi lưu lượng TCP qua điện thoại. Trò chơi dùng UDP và ứng dụng bỏ qua proxy có thể làm lộ địa chỉ của bạn. Khi dùng xong, hãy khôi phục cài đặt proxy cũ. Nếu việc chia sẻ dừng lại, điện thoại sẽ thử bật lại khi VPN kết nối lại. Địa chỉ điểm phát sóng mới có thể cần bạn cho phép lại.

## Ba cách nếu bạn dùng iPhone

Tính năng [Điểm truy cập cá nhân](https://support.apple.com/en-us/111785) trên iOS chia sẻ trực tiếp dữ liệu di động và không chuyển ứng dụng VPN của bên thứ ba sang thiết bị khác. Hãy dùng một trong ba cách sau:

1. Chỉ bật Điểm truy cập cá nhân trên iPhone để lấy Internet, rồi chạy [Proxy Workbench trên máy tính](connect.vi.md) hoặc [Workbench VPN trên Android](phone-android.vi.md).
2. Chạy [Proxy Workbench trên máy tính](phone-iphone.vi.md) trong cùng mạng Wi-Fi rồi chia sẻ VPN sang iPhone và thiết bị khác (hoặc dùng [cổng mạng gia đình trên Linux](home-gateway.vi.md)).
3. Thiết lập kết nối tới [máy chủ của riêng bạn](i-have-a-key.vi.md) trên [bộ định tuyến](home-router.vi.md), rồi kiểm tra kết nối trên từng thiết bị.

## Nếu không hoạt động

- Điện thoại Android không hỏi xin phép. Hãy bật chia sẻ kết nối qua USB hoặc điểm phát sóng trước khi chạm **Bật chia sẻ**, và tránh dùng Wi-Fi khách có cách ly thiết bị.
- Mất Internet sau khi dừng. Đặt lại proxy về Tắt trên điện thoại thứ hai hoặc máy tính.
- Lưu ý quyền riêng tư. Đừng nhập mật khẩu hoặc mở ngân hàng qua máy chủ miễn phí của người lạ ([Ứng dụng có an toàn không?](is-it-safe.vi.md)).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
