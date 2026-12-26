---
layout: guide
lang: vi
title: "Một chương trình qua VPN"
description: "Cho một chương trình đi ngoài VPN, hoặc chỉ cho duy nhất một chương trình đi qua VPN."
entrance: open
order: 9
---

# Một chương trình qua VPN

[English](one-program.md)

Một trò chơi hoặc phần mềm ngân hàng không chịu chạy khi bật VPN? Hãy cho nó ra mạng trực tiếp. Hoặc ngược lại: chỉ một chương trình cần dùng VPN.

## Một chương trình không qua VPN, trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi nhấn **Choose which sites go through the connection** (Chọn trang web nào đi qua kết nối).
3. Dưới mục **Programs without the VPN** (Chương trình không dùng VPN), nhấn **Choose a program** (Chọn chương trình) rồi chọn tệp của chương trình đó. Lựa chọn được lưu ngay.
4. Chương trình đó có mở thêm một chương trình khác, ví dụ trò chơi mở từ trình khởi chạy? Hãy thêm cả chương trình kia nữa.

Các trang web sẽ thấy địa chỉ thật của bạn trong những chương trình này. Danh sách sẽ tạm chờ khi **Always hide my address** (Luôn ẩn địa chỉ của tôi) đang bật. Trên máy Mac chạy macOS 27 sẽ không có nút này: máy Mac đó không phân biệt từng chương trình. Hãy chọn **Everything except** (Tất cả ngoại trừ) rồi tự ghi các trang web.

## Chỉ một chương trình qua VPN, trên máy tính

1. Ở cùng nơi đó, chọn **Only programs that I set up myself** (Chỉ chương trình tôi tự cài đặt) rồi nhấn **Save** (Lưu).
2. Nhấn **Connect** (Kết nối) rồi mở **Details** (Chi tiết). Sao chép **Local address** (Địa chỉ cục bộ).
3. Trong cài đặt chương trình của bạn, tìm mục proxy rồi nhập địa chỉ này.

Trình duyệt và mọi chương trình khác sẽ ra mạng bình thường như trước.

## Trên điện thoại Android

1. Trong [Workbench VPN](phone-android.vi.md), chạm **Thêm**, rồi chạm **Ứng dụng nào dùng VPN**.
2. Tắt những ứng dụng cần đi ngoài VPN. Có thể chọn tối đa 50 ứng dụng.

## Nếu không hoạt động

- **Chương trình vẫn đi qua VPN.** Hãy đóng chương trình rồi mở lại. Trên Linux hãy chọn đúng tệp chương trình, thường nằm ở `/usr/lib` hoặc `/opt`. Snap, Flatpak và AppImage không hoạt động theo cách này.
- **Dòng đó báo “not found” (không tìm thấy).** Bản cập nhật đã di chuyển chương trình. Hãy xóa dòng đó rồi chọn lại.
- **Chương trình không có ô nhập proxy.** Khi đó dùng [**Entire computer**](whole-computer.vi.md) (Toàn bộ máy tính) kèm danh sách chương trình đi ngoài VPN sẽ dễ hơn.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
