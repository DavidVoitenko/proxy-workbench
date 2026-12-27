---
layout: guide
lang: vi
title: "Windows 7: chia sẻ VPN từ một máy tính mới hơn"
description: "Đưa lưu lượng trình duyệt của máy tính Windows 7 qua Proxy Workbench đang chạy trên một máy tính mới hơn trong mạng nhà."
entrance: open
order: 40
---

# Windows 7: chia sẻ VPN từ một máy tính mới hơn

[English](windows-7.md)

Proxy Workbench không chạy trên Windows 7, vì vậy một máy tính Windows 7 cũ hơn có thể dùng nhờ VPN của một máy tính mới hơn trong cùng mạng gia đình.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Trên một máy tính Windows, macOS hoặc Linux mới hơn trong cùng mạng gia đình, mở Proxy Workbench, vào **Internet** rồi nhấn **Connect** (Kết nối).
2. Mở **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Console, or a TV with a proxy setting** (Tất cả cách và cài đặt → Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến → TV và máy chơi game → Máy chơi game, hoặc TV có cài đặt proxy), rồi nhấn **Show the address and the port** (Hiển thị địa chỉ và cổng). Ghi lại **Address** (Địa chỉ) và **Port** (Cổng) (thường là `8888`, `8080` hoặc `3128`).
3. Kết nối máy tính Windows 7 vào cùng bộ định tuyến ở nhà (bằng Wi-Fi hoặc dây cáp, không dùng mạng khách).
4. Trên Windows 7, mở **Control Panel → Network and Internet → Internet Options → Connections → LAN settings**.
5. Đánh dấu **Use a proxy server for your LAN**, nhập **Address** (Địa chỉ) và **Port** (Cổng) từ máy tính mới hơn, đánh dấu **Bypass proxy server for local addresses**, rồi nhấn **OK** hai lần.
6. Mở một trang web trên Windows 7 (lần đầu có thể không tải được), nhấn **Yes, allow** (Có, cho phép) trên máy tính mới hơn rồi tải lại trang.

[Microsoft đã ngừng cập nhật bảo mật cho Windows 7](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) từ tháng 1 năm 2020. Không dùng Windows 7 cho ngân hàng trực tuyến, mật khẩu email hay tài khoản nhạy cảm, và không gửi thông tin đăng nhập qua máy chủ miễn phí của người lạ ([Có an toàn không?](is-it-safe.vi.md)).

Một số chương trình bỏ qua cài đặt proxy LAN của Windows. Trong Firefox, hãy chọn **Use system proxy settings** hoặc nhập cùng địa chỉ và cổng đó. Khi máy tính mới hơn tắt hoặc ngừng chia sẻ, hãy bỏ dấu tick ở **Use a proxy server for your LAN** trên Windows 7 để máy có thể vào lại Internet.

## Nếu không hoạt động

- **Máy tính mới hơn không hỏi cho phép.** Đảm bảo cả hai máy đều dùng chung một mạng gia đình (không phải mạng khách). Nếu tường lửa của máy mới hơn hỏi về kết nối đến, hãy cho phép.
- **Đang chạy tốt nhưng ngừng sau khi khởi động lại.** Bộ định tuyến có thể đã cấp địa chỉ mới cho máy tính mới hơn. Kiểm tra lại trang chia sẻ và cập nhật địa chỉ trên Windows 7.
- **Không có Internet sau khi dừng.** Bỏ dấu tick ở **Use a proxy server for your LAN** trong mục **LAN settings** của Windows 7.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
