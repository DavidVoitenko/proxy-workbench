---
layout: guide
lang: vi
title: "Proxy miễn phí hoạt động cho Telegram"
description: "Giúp Telegram hoạt động bằng cầu nối cục bộ không qua máy chủ người lạ, proxy SOCKS5 miễn phí được kiểm tra mỗi 3 giờ hoặc VPN một nút bấm."
entrance: open
order: 7.5
---

# Proxy miễn phí hoạt động cho Telegram

[English](free-telegram-proxy.md)

Bạn có ba cách trong Proxy Workbench: cầu nối cục bộ trên máy tính không cần máy chủ bên thứ ba, proxy SOCKS5 miễn phí đã kiểm tra từ [trang máy chủ](https://proxyworkbench.com/servers.vi.html#links-proxies) hoặc từ ứng dụng, hay VPN đầy đủ chỉ với một nút bấm.

**Nút cần chọn: Turn on for Telegram (Bật cho Telegram)**

## 1. Cầu nối cục bộ trên máy tính (không qua máy chủ bên thứ ba)

Phù hợp nhất để nhắn tin trên máy tính mà không gửi lưu lượng qua người lạ:

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet**.
2. Mở **All ways and settings → Free ways: without a server, Telegram → Telegram** (Tất cả cách và cài đặt → Cách miễn phí: không cần máy chủ, Telegram → Telegram).
3. Nhấn **Turn on for Telegram** (Bật cho Telegram), rồi nhấn **Open in Telegram** (Mở trong Telegram).
4. Trong Telegram, nhấn **Connect Proxy** (Kết nối proxy) (`127.0.0.1`). Giữ Proxy Workbench chạy trong lúc bạn trò chuyện.

Các bước đầy đủ và cách tắt sau đó: [Khôi phục Telegram](telegram.vi.md).

## 2. Proxy SOCKS5 miễn phí đã kiểm tra

- **Từ trang trực tiếp:** mở [servers.vi.html](https://proxyworkbench.com/servers.vi.html#links-proxies) rồi sao chép `proxies/socks5.txt` (GitHub kiểm tra và cập nhật mỗi 3 giờ; dùng liên kết **bản phản chiếu** nếu GitHub không mở được). Dán một địa chỉ vào cài đặt proxy của Telegram.
- **Trong ứng dụng trên máy tính:** chọn **Check → More settings** (Kiểm tra → Cài đặt thêm), chọn **Telegram web page** (Trang web Telegram) trong mục **What do you need?** (Bạn cần gì?), rồi nhấn **Find** (Tìm). Nhấn **Copy** (Sao chép) để lấy danh sách địa chỉ hoạt động, hoặc bật **Gateway** (Cổng) (`127.0.0.1:8899`) rồi nhấn **Open in Telegram Desktop** (Mở trong Telegram Desktop). Xem [Tìm proxy miễn phí](find-free-proxies.vi.md) và [Một địa chỉ cho chương trình của tôi](one-address.vi.md).
- **Trên điện thoại Android:** trong **Workbench VPN**, mở **Thêm → Proxy miễn phí → Tìm proxy**, lọc theo **SOCKS5**, sao chép một địa chỉ rồi dán vào cài đặt proxy của Telegram.

## Thành thật về proxy miễn phí cho Telegram

- **Cuộc gọi thoại và video:** việc kiểm tra **Telegram web page** (Trang web Telegram) chỉ thử trang web công khai, không thử cuộc gọi. Đa số proxy SOCKS5 miễn phí và cổng cục bộ không truyền UDP. Để gọi điện, hãy kết nối bằng một nút bấm và bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md) (hoặc dùng **Workbench VPN** trên Android với máy chủ hỗ trợ UDP).
- **Tuổi thọ ngắn:** proxy miễn phí nhanh ngừng hoạt động. Hãy kiểm tra lại ngay trước khi dùng.
- **An toàn:** người lạ vận hành proxy miễn phí. Proxy Workbench không bao giờ hỏi mã đăng nhập hay mật khẩu Telegram của bạn ([Hỏi đáp Telegram](https://telegram.org/faq)). Telegram vẫn tự mã hóa tin nhắn như bình thường.
- **Proxy riêng của bạn:** nếu bạn có danh sách SOCKS5 hoặc MTProto riêng, xem [Chuyển cài đặt SOCKS5 và MTProto cá nhân](../gateway/telegram-profile.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
