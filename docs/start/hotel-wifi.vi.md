---
layout: guide
lang: vi
title: "Wi-Fi khách sạn, quán cà phê hoặc sân bay"
description: "Đăng nhập trên trang Wi-Fi trước, sau đó để Proxy Workbench tự kết nối."
entrance: open
order: 36
---

# Wi-Fi khách sạn, quán cà phê hoặc sân bay

[English](hotel-wifi.md)

Wi-Fi khách sạn, quán cà phê hoặc sân bay yêu cầu bạn đăng nhập trên trang riêng của họ, và VPN có thể chặn trang đó hoặc bị kẹt khi kết nối.

1. Kết nối vào Wi-Fi khách sạn hoặc quán cà phê, rồi mở Proxy Workbench. Trên máy tính, vào **Internet → Kết nối**; trên Android, chạm **Kết nối**.
2. Khi ứng dụng báo mạng yêu cầu đăng nhập trước: trên máy tính, hãy mở một trang web bình thường trên trình duyệt để trang đăng nhập Wi-Fi hiện ra. Trên Android, chạm **Mở trang đăng nhập** (hoặc **Đăng nhập**): chỉ trang đăng nhập đó đi ngoài VPN, còn các ứng dụng khác vẫn được bảo vệ.
3. Hoàn tất đăng nhập (số phòng, mã truy cập hoặc nút đồng ý) rồi đóng trang đăng nhập.
4. Chờ vài giây. Trên máy tính, quá trình tìm kiếm sẽ tự tiếp tục (ứng dụng theo dõi tối đa 30 phút). Trên Android, quá trình tìm kiếm tự bắt đầu sau khi đăng nhập.
5. Để dùng cho những chuyến đi sau trên máy tính, mở **Tất cả cách và cài đặt → Mạng lạ**, đánh dấu Wi-Fi ở nhà bằng **Đây là mạng của tôi**, rồi tích **Tự bật VPN trên mạng tôi chưa đánh dấu là của mình**. Những giây đầu tiên trong mạng mới vẫn đi ngoài VPN.

Nếu **Luôn ẩn địa chỉ của tôi**, bảo vệ **Kép** hoặc Tor đang bật, Internet sẽ bị giữ đóng cho tới khi kết nối xong. Hãy nhấn **Ngắt kết nối** trước, đăng nhập trên trang Wi-Fi, rồi nhấn **Kết nối** lại ([Mọi thứ về kết nối](../vpn/connection-control.md)).

Trên Wi-Fi công cộng, không bao giờ nhập mật khẩu hoặc mở ngân hàng qua máy chủ miễn phí của người lạ ([Có an toàn không?](is-it-safe.vi.md)).

## Nếu không hoạt động

- **Trang đăng nhập không mở ra.** Nhấn **Ngắt kết nối** trên máy tính hoặc Android, mở một trang web đơn giản trên trình duyệt để hiện màn hình đăng nhập, hoàn tất đăng nhập rồi nhấn **Kết nối** lại.
- **Vẫn không có kết nối sau khi đăng nhập.** Chờ một chút rồi nhấn **Thử lại** trên máy tính hoặc Android, hoặc kiểm tra xem Wi-Fi khách sạn có chặn cổng VPN không ([Đã kết nối nhưng không mở được gì](connected-but-nothing-opens.vi.md)).
- **Ứng dụng không tự tiếp tục.** Hãy để Proxy Workbench mở trong lúc đăng nhập. Nếu ứng dụng vẫn đứng yên, hãy tự nhấn **Kết nối**.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
