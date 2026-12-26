---
layout: guide
lang: vi
title: "Máy chủ Minecraft từ chối VPN hoặc proxy"
description: "Cho Minecraft đi trực tiếp trong khi các ứng dụng khác vẫn dùng VPN, trên máy tính hoặc Android."
entrance: open
order: 23
---

# Máy chủ Minecraft từ chối VPN hoặc proxy

[English](minecraft.md)

Một máy chủ Minecraft nhiều người chơi từ chối kết nối khi bạn đang bật VPN hoặc proxy.

Nhiều máy chủ nhiều người chơi chặn các địa chỉ VPN và proxy đã biết để ngăn bot và lách lệnh cấm. [Trợ giúp Minecraft](https://help.minecraft.net/hc/en-us) cũng khuyên kiểm tra VPN, proxy, tường lửa, NAT và cổng khi chơi mạng bị lỗi. Chỉ tạo ngoại lệ nếu bạn đồng ý cho máy chủ trò chơi thấy địa chỉ IP của mình. Các chương trình khác dùng chung tệp Java đó cũng có thể đi ngoài VPN.

## Trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi nhấn **Choose which sites go through the connection** (Chọn trang web đi qua kết nối).
3. Trên Windows hoặc Linux, dưới mục **Programs without the VPN** (Chương trình không qua VPN), nhấn **Choose a program** (Chọn một chương trình) rồi thêm cả Minecraft Launcher lẫn tệp trò chơi hoặc tệp Java mà nó khởi chạy (xem [Một chương trình qua VPN](one-program.vi.md)).
4. Nếu máy Mac của bạn không có mục chọn chương trình, hãy chọn **Everything except** (Tất cả trừ) rồi nhập tên miền của máy chủ. Cách này cũng bao gồm các tên miền phụ.
5. Nhấn **Save** (Lưu), khởi động lại Minecraft rồi vào lại máy chủ.

## Trên điện thoại Android

1. Mở [Workbench VPN](phone-android.vi.md) rồi chạm **Thêm**, sau đó chạm **Ứng dụng nào dùng VPN**.
2. Tắt Minecraft để trò chơi đi trực tiếp trong khi các ứng dụng khác vẫn qua VPN.
3. Đóng rồi mở lại Minecraft.

Trên máy tính, danh sách ngoại lệ tạm dừng khi bạn bật **Always hide my address** (Luôn ẩn địa chỉ của tôi). Luôn tuân thủ quy định về VPN và proxy của từng máy chủ.

## Nếu không hoạt động

- Máy chủ vẫn từ chối bạn. Kiểm tra xem bạn đã thêm đúng tệp thực thi Java mà trình khởi chạy dùng hay chưa.
- Chính Minecraft bị chặn trên mạng của bạn. Giữ VPN bật, bật **Entire computer** (Toàn bộ máy tính) và thử **Another server** (Máy chủ khác) hoặc [proxy riêng của bạn](own-proxy.vi.md) thay vì loại trừ trò chơi.
- Lỗi chơi mạng khác. Đảm bảo phiên bản trò chơi khớp với máy chủ và kiểm tra mẹo về tài khoản hoặc tường lửa trên [Trợ giúp Minecraft](https://help.minecraft.net/hc/en-us).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
