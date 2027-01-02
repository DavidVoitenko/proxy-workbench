---
layout: guide
lang: vi
title: "Kết nối qua proxy riêng của tôi"
description: "Dán nội dung người bán gửi. Ứng dụng sẽ kiểm tra proxy trên các trang web của bạn rồi kết nối."
entrance: open
order: 10
---

# Kết nối qua proxy riêng của tôi

[English](own-proxy.md)

Bạn đã mua một proxy và muốn máy tính hoặc điện thoại ra mạng qua đó giống như qua VPN. Bạn không cần gõ lại gì cả: ứng dụng đọc được một dòng đơn, một bảng, thư có “Login: … Password: …” và liên kết Telegram.

**Nút cần nhấn: Kiểm tra và kết nối**

## Trên máy tính

1. Sao chép toàn bộ nội dung người bán đã gửi.
2. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Nhấn **Tôi có proxy riêng** rồi dán nội dung đã sao chép vào ô.
4. Nhấn **Kiểm tra và kết nối**. Ứng dụng sẽ xác định loại proxy, kiểm tra xem trang web có mở được qua đó không rồi kết nối.
5. Khi thấy **Bạn đã kết nối**, hãy xem quốc gia. Nếu tin nhắn của người bán ghi một nước nhưng trang web lại thấy nước khác, ứng dụng sẽ báo cho bạn biết.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Tin nhắn của người bán trong ô nhập, bên dưới là nút Kiểm tra và kết nối" width="440">

## Trên điện thoại

- **Android:** trong [Workbench VPN](phone-android.vi.md), chạm **Thêm**, rồi chạm **Máy chủ hoặc proxy của tôi**. Dán dòng đó vào rồi chạm **Kiểm tra và kết nối**.
- **iPhone:** thêm proxy trên máy tính trước, sau đó [chuyển sang điện thoại bằng mã](phone-iphone.vi.md#3-dùng-proxy-riêng).

## Một địa chỉ hay nhiều địa chỉ

- **Nhiều proxy.** Dán tất cả, mỗi dòng một proxy. Ứng dụng sẽ dùng cái nhanh nhất và tự chuyển khi một cái bị lỗi. Khi không còn proxy nào của bạn phản hồi, ứng dụng sẽ hỏi trước khi lấy máy chủ miễn phí.
- **Luôn dùng cùng một địa chỉ.** Mở **Tất cả cách và cài đặt → Dành cho người có kinh nghiệm → Máy chủ của tôi** rồi nhấn **Dùng** bên cạnh một proxy. Ứng dụng sẽ giữ nguyên proxy đó.
- **Mỗi kết nối một địa chỉ mới.** Cách đó dành cho chương trình, không dành cho trình duyệt: [Một địa chỉ cho chương trình của tôi](one-address.vi.md).
- **Kiểm tra danh sách dài trên trang web của bạn.** Xem [Kiểm tra danh sách riêng](check-my-list.vi.md).

**Điều cần biết.** Người bán thấy bạn mở những trang web nào. Proxy thông thường không mã hóa nên nhà mạng và chủ Wi-Fi cũng thấy được.

## Nếu không hoạt động

- **“Sai tên đăng nhập hoặc mật khẩu”.** Hãy sao chép lại lần nữa. Một số người bán chỉ cho truy cập từ địa chỉ Internet bạn đã khai báo trong tài khoản trên trang web của họ.
- **Proxy không phản hồi.** Kiểm tra trong tài khoản xem proxy đã được thanh toán và bật chưa.
- **Ứng dụng hỏi loại proxy.** Tìm trong tin nhắn của người bán chữ HTTP, HTTPS hoặc SOCKS5 rồi chọn loại đó.
- **SOCKS4.** VPN không dùng được loại cũ này. Hãy hỏi người bán để đổi sang SOCKS5.
- **Trang web từ chối địa chỉ.** Nhiều người đang dùng chung một proxy. Hãy xin địa chỉ khác.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
