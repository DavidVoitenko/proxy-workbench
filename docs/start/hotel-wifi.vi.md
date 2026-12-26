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

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Kết nối vào Wi-Fi khách sạn hoặc quán cà phê, rồi mở Proxy Workbench. Trên máy tính, vào **Internet → Connect** (Kết nối); trên Android, chạm **Kết nối**.
2. Khi ứng dụng báo mạng yêu cầu đăng nhập trước: trên máy tính, hãy mở một trang web bình thường trên trình duyệt để trang đăng nhập Wi-Fi hiện ra. Trên Android, chạm **Mở trang đăng nhập** (hoặc **Đăng nhập**): chỉ trang đăng nhập đó đi ngoài VPN, còn các ứng dụng khác vẫn được bảo vệ.
3. Hoàn tất đăng nhập (số phòng, mã truy cập hoặc nút đồng ý) rồi đóng trang đăng nhập.
4. Chờ vài giây. Trên máy tính, quá trình tìm kiếm sẽ tự tiếp tục (ứng dụng theo dõi tối đa 30 phút). Trên Android, quá trình tìm kiếm tự bắt đầu sau khi đăng nhập.
5. Để dùng cho những chuyến đi sau trên máy tính, mở **All ways and settings → Unfamiliar networks** (Tất cả cách và cài đặt → Mạng lạ), đánh dấu Wi-Fi ở nhà bằng **This network is mine** (Mạng này là của tôi), rồi tích **Turn the VPN on in networks I have not marked as mine** (Bật VPN trong các mạng tôi chưa đánh dấu là của mình). Những giây đầu tiên trong mạng mới vẫn đi ngoài VPN.

Nếu **Always hide my address** (Luôn ẩn địa chỉ của tôi), bảo vệ **Double** (Kép) hoặc Tor đang bật, Internet sẽ bị giữ đóng cho tới khi kết nối xong. Hãy nhấn **Disconnect** (Ngắt kết nối) trước, đăng nhập trên trang Wi-Fi, rồi nhấn **Connect** (Kết nối) lại ([Mọi thứ về kết nối](../vpn/connection-control.md)).

Trên Wi-Fi công cộng, không bao giờ nhập mật khẩu hoặc mở ngân hàng qua máy chủ miễn phí của người lạ ([Có an toàn không?](is-it-safe.vi.md)).

## Nếu không hoạt động

- **Trang đăng nhập không mở ra.** Nhấn **Disconnect** (Ngắt kết nối) trên máy tính hoặc **Ngắt kết nối** trên Android, mở một trang web đơn giản trên trình duyệt để hiện màn hình đăng nhập, hoàn tất đăng nhập rồi nhấn **Connect** (Kết nối) lại.
- **Vẫn không có kết nối sau khi đăng nhập.** Chờ một chút rồi nhấn **Try again** (Thử lại) trên máy tính hoặc **Thử lại** trên Android, hoặc kiểm tra xem Wi-Fi khách sạn có chặn cổng VPN không ([Đã kết nối nhưng không mở được gì](connected-but-nothing-opens.vi.md)).
- **Ứng dụng không tự tiếp tục.** Hãy để Proxy Workbench mở trong lúc đăng nhập. Nếu ứng dụng vẫn đứng yên, hãy tự nhấn **Connect** (Kết nối) hoặc **Kết nối**.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
