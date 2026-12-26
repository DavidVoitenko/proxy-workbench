---
layout: guide
lang: vi
title: "Chọn gì: proxy, VPN, Tor hay DNS"
description: "VPN là gì, nhà mạng thấy gì và mỗi cách ẩn thông tin gì khỏi nhà mạng, trang web và chủ máy chủ."
entrance: open
order: 4.5
---

# Chọn gì: proxy, VPN, Tor hay DNS

[English](vpn-proxy-tor-dns.md)

## VPN là gì và nhà mạng thấy gì

VPN là đường dẫn được mã hóa từ thiết bị của bạn đến một máy tính khác là máy chủ. Các trang web được mở từ đó. Nhà cung cấp Internet thấy bạn kết nối tới máy chủ nào, vào lúc nào và lượng dữ liệu truyền đi bao nhiêu, nhưng không thấy bạn mở trang web nào. Thay vào đó, chủ máy chủ sẽ thấy thông tin này. Vì vậy VPN không giúp bạn vô hình: nó chỉ chuyển niềm tin từ nhà mạng sang chủ máy chủ.

<!-- who-sees -->

## Thông tin gì được ẩn khỏi ai

| Cách | Khỏi nhà mạng: bạn mở trang nào | Khỏi trang web: địa chỉ của bạn | Khỏi chủ máy chủ |
| --- | --- | --- | --- |
| Proxy | Thường không ẩn | Ẩn, trong chương trình sử dụng nó | Thấy địa chỉ của bạn và các trang web |
| VPN | Ẩn | Ẩn | Thấy địa chỉ của bạn và các trang web |
| Tor | Ẩn | Ẩn | Không có một chủ máy chủ nào thấy cả hai |
| DNS mã hóa | Chỉ ẩn yêu cầu tra cứu: nhà mạng vẫn thường đoán được trang web | Không ẩn | Dịch vụ DNS thấy địa chỉ của bạn và tên trang bạn hỏi |

**Proxy.** Là cầu nối trung gian cho một chương trình, ví dụ trình duyệt. Hầu hết proxy miễn phí không mã hóa, nên nhà mạng vẫn thấy bạn mở trang nào.

**VPN.** Đưa trình duyệt, hoặc toàn bộ máy tính, đi qua một máy chủ. Cuộc gọi trong trình duyệt và một số chương trình vẫn có thể đi ngoài VPN trừ khi bật cho [toàn bộ máy tính](whole-computer.vi.md).

**Tor.** Chuyển kết nối qua nhiều máy chủ của những người khác nhau. Cách này chậm. Nhà mạng có thể thấy bạn đang dùng Tor và nhiều trang web nghi ngờ các địa chỉ của Tor. Máy chủ cuối thấy trang web nhưng không thấy địa chỉ của bạn. [Tor trong ứng dụng](../vpn/tor-and-warp.md).

**DNS mã hóa.** Chỉ ẩn câu hỏi “địa chỉ của trang web này là gì” và ngăn câu trả lời bị tráo đổi. Nó giúp vượt qua các kiểu chặn đơn giản và không phải là VPN.

Với mọi cách, trang web vẫn biết bạn là ai một khi bạn đăng nhập. Với `https://`, chủ máy chủ chỉ thấy tên trang web, không thấy nội dung bạn đọc và gõ. Máy chủ miễn phí thuộc về người lạ: đừng dùng cho ngân hàng và mật khẩu. Xem thêm: [Có an toàn không?](is-it-safe.vi.md)

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
