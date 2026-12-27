---
layout: guide
lang: vi
title: "Dùng Spotify qua Proxy Workbench"
description: "Nhập địa chỉ proxy nội bộ vào Spotify trên máy tính, hoặc kết nối Spotify trên Android."
entrance: open
order: 25
---

# Dùng Spotify qua Proxy Workbench

[English](spotify.md)

Spotify không mở được trên mạng của bạn, hoặc bạn chỉ muốn ứng dụng Spotify trên máy tính đi qua Proxy Workbench.

## Trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi nhấn **Choose which sites go through the connection** (Chọn trang web nào đi qua kết nối).
3. Chọn **Only programs that I set up myself** (Chỉ các chương trình tôi tự thiết lập) rồi nhấn **Save** (Lưu) (hoặc để chế độ VPN bình thường nếu các ứng dụng khác cũng cần; xem [Một chương trình đi qua VPN](one-program.vi.md)).
4. Chọn **Country** (Quốc gia) nếu cần. Nhấn **Connect** (Kết nối). Các ứng dụng khác vẫn giữ kết nối thông thường và có thể lộ địa chỉ của bạn.
5. Mở **Details** (Chi tiết) rồi sao chép **Local address** (Địa chỉ nội bộ) (`127.0.0.1` và số cổng).
6. Trong ứng dụng Spotify trên máy tính, mở menu hồ sơ → Settings (Cài đặt), cuộn tới mục Proxy settings (Cài đặt proxy), chọn HTTP hoặc SOCKS5, nhập `127.0.0.1` cùng số cổng đó rồi khởi động lại Spotify.

## Trên điện thoại Android

Spotify trên Android không có ô nhập proxy. Mở [Workbench VPN](phone-android.vi.md), chọn một quốc gia được hỗ trợ trong mục **Quốc gia**, rồi chạm **Kết nối**.

## Quy định của Spotify nói gì

Trang [Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) lưu ý rằng VPN hoặc proxy có thể gây ra lỗi bảo vệ và yêu cầu người dùng tắt chúng. Quốc gia của tài khoản gắn liền với nơi bạn đăng ký và phương thức thanh toán ([Cài đặt quốc gia hoặc vùng của Spotify](https://support.spotify.com/us/article/country-region-settings/)). Đừng nhập mật khẩu Spotify hay thông tin thẻ thanh toán qua máy chủ công cộng miễn phí ([Ứng dụng có an toàn không?](is-it-safe.vi.md)).

## Nếu không hoạt động

- Spotify báo không thể xử lý yêu cầu. Nhấn **Another server** (Máy chủ khác) hoặc thử [proxy của riêng bạn](own-proxy.vi.md) nếu địa chỉ dùng chung bị đánh dấu.
- Không thấy mục Proxy hoặc không hoạt động. Đặt proxy của Spotify về No Proxy hoặc Auto-detect, rồi chuyển Proxy Workbench về **Everything** (Mọi thứ) và bật **Entire computer** (Toàn bộ máy tính) ([Chọn dữ liệu đi qua VPN](whole-computer.vi.md)).
- Spotify ngừng hoạt động sau khi bạn đóng Proxy Workbench. Chuyển cài đặt proxy của Spotify về Auto-detect hoặc No Proxy khi ứng dụng không chạy.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
