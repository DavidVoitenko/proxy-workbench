---
layout: guide
lang: vi
title: "Roblox không mở được hoặc bị ngắt kết nối"
description: "Kết nối Roblox trên máy tính hoặc điện thoại Android và xem quy định của Roblox nói gì về VPN."
entrance: open
order: 21
---

# Roblox không mở được hoặc bị ngắt kết nối

[English](roblox.md)

Roblox không mở được, không tải được trò chơi hoặc bị ngắt kết nối trên mạng của bạn.

## Trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **Connect** (Kết nối) rồi chờ **You are connected** (Đã kết nối).
3. Mở **All ways and settings** (Tất cả cách và cài đặt) rồi bật **Entire computer** (Toàn bộ máy tính). Roblox là ứng dụng riêng, không chỉ chạy trên trình duyệt; xem [Chọn thứ đi qua VPN](whole-computer.vi.md).
4. Nếu Roblox cần một quốc gia khác, nhấn **Country** (Quốc gia) rồi chọn ([Chọn quốc gia](choose-country.vi.md)).
5. Mở Roblox và thử vào một trò chơi.

## Trên điện thoại Android

1. Mở [Workbench VPN](phone-android.vi.md) rồi chạm **Kết nối**. Đảm bảo ứng dụng kết nối qua máy chủ, không phải **Không dùng máy chủ**.
2. Chạm **Thêm**, rồi chọn **Trò chơi và cuộc gọi**, sau đó chạm **Tìm máy chủ cho trò chơi** (hoặc chọn **Dùng cho: mọi việc** → **Trò chơi** trên màn hình chính).
3. Để chỉ cho Roblox đi qua VPN, đánh dấu ứng dụng đó dưới mục **Chỉ trò chơi dùng VPN**. Các ứng dụng khác sẽ đi trực tiếp và thấy địa chỉ thật của bạn.

## Quy định của Roblox nói gì

Roblox tự động xác định vị trí tài khoản qua các tín hiệu thiết bị, bao gồm địa chỉ IP ([Roblox Account Location](https://en.help.roblox.com/hc/en-us/articles/23030386766484-Account-Location)). Trước khi kết nối, hãy đọc [Điều khoản sử dụng Roblox](https://en.help.roblox.com/hc/en-us/articles/115004647846-Roblox-Terms-of-Use) và [Tiêu chuẩn cộng đồng](https://about.roblox.com/community-standards), vì đổi vị trí liên tục có thể kích hoạt kiểm tra bảo mật hoặc giới hạn tài khoản. Máy chủ miễn phí do người lạ vận hành: đừng nhập mật khẩu hay thông tin thanh toán qua đó ([Có an toàn không?](is-it-safe.vi.md)).

## Nếu không hoạt động

- Độ trễ cao hoặc bị ngắt kết nối. VPN hiếm khi giảm ping; nó hữu ích khi trò chơi bị chặn. Nhấn **Another server** (Máy chủ khác). Máy chủ miễn phí thường thay đổi nên [máy chủ riêng của bạn](own-server.vi.md) hoặc [proxy riêng của bạn](own-proxy.vi.md) ổn định hơn.
- Ứng dụng hiện On (Bật) nhưng không qua máy chủ. Chọn một quốc gia dưới mục **Country** (Quốc gia), hoặc bật **Always hide my address** (Luôn ẩn địa chỉ của tôi) để ứng dụng bỏ qua các cách không có máy chủ.
- Chỉ trình duyệt dùng VPN. Kiểm tra xem **Entire computer** (Toàn bộ máy tính) đã bật chưa và bạn đã xác nhận yêu cầu quyền của hệ thống chưa.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
