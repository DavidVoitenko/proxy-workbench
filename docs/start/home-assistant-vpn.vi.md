---
layout: guide
lang: vi
title: "Dùng Home Assistant làm proxy VPN"
description: "Tạo ứng dụng Home Assistant cục bộ và kết nối thiết bị có cài đặt proxy HTTP hoặc SOCKS5 tới máy chủ VLESS riêng của bạn."
entrance: open
order: 34.2
---

# Dùng Home Assistant làm proxy VPN

[English](home-assistant-vpn.md)

Dùng cách này trên Home Assistant OS có Supervisor trên máy tính Intel, AMD hoặc ARM 64-bit. Thiết bị hoặc ứng dụng cần có các ô nhập proxy, tên người dùng và mật khẩu. Chỉ những yêu cầu gửi tới proxy này mới đi qua nó. Các ứng dụng khác, DNS và UDP vẫn có thể đi trực tiếp. Nếu TV của bạn chỉ có ô cổng (gateway) và DNS, hãy dùng [cổng Linux có dây](home-gateway.vi.md).

Ứng dụng cục bộ này dùng cùng ảnh container với cổng mạng. Supervisor cấp cho nó một mạng nội bộ. Các tuyến đường và DNS của Home Assistant vẫn giữ nguyên. [Bảng theo dõi](../automation/home-assistant.md) là một ứng dụng riêng.

## Cài đặt cục bộ

1. Trên máy tính đã cài Proxy Workbench, chạy lệnh sau trong một thư mục bạn có quyền ghi. Chọn một tên thư mục mới.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Sao chép toàn bộ thư mục, bao gồm `.dockerignore`, vào `/addons/pw_home` trên Home Assistant, chẳng hạn qua thư mục chia sẻ Samba cục bộ. Đừng để khóa bí mật trong thư mục này.
3. Mở **Settings → Apps → App store** (trước đây là **Add-ons**). Kiểm tra bản cập nhật trong menu, tìm **Proxy Workbench Home** ở mục ứng dụng cục bộ rồi chọn **Install**. Quá trình dựng cần ảnh đã phát hành cho phiên bản của bạn. Xem [hướng dẫn Supervisor](https://developers.home-assistant.io/docs/apps/tutorial/).
4. Mở **Configuration**. Trong `server`, dán một liên kết VLESS cá nhân có TLS hoặc Reality. Đặt `password` thành mật khẩu ngẫu nhiên mới dài từ 12 đến 255 ký tự ASCII in được, không có dấu cách. Bảo vệ quyền truy cập vào cài đặt và bản sao lưu. Chúng chứa cả hai thông tin bí mật này.
5. Chỉ trong mạng nhà đáng tin cậy, đặt cổng máy chủ cho `7890/tcp` thành `7890` nếu cổng còn trống. Đặt `enabled` thành true, lưu rồi nhấn **Start**. Ứng dụng khởi động thủ công. Mỗi lần khởi động, ứng dụng tải thành phần VPN vào một thư mục tạm mới.

## Kết nối một ứng dụng và kiểm tra

Chọn HTTP proxy hoặc SOCKS5 trong ứng dụng khách. Dùng địa chỉ cục bộ của Home Assistant, cổng bạn đã chọn, tên người dùng `workbench` và mật khẩu mới của bạn. Với SOCKS5, hãy chọn DNS từ xa (remote DNS) nếu có. Mật khẩu đi qua mạng nội bộ không mã hóa. Giữ cổng đóng với Internet. Tắt chế độ tự động chuyển về kết nối trực tiếp trong ứng dụng khách.

[Kiểm tra địa chỉ](check-connection.vi.md) trong ứng dụng đó. Dừng ứng dụng Home Assistant rồi mở một trang mới. Nếu trang vẫn tải, hãy kiểm tra xem ứng dụng khách có tự chuyển sang kết nối trực tiếp hay không.

## Hoàn tác

Khôi phục cài đặt proxy trước đó của ứng dụng khách. Dừng ứng dụng, tắt `enabled`, xóa cổng máy chủ rồi lưu. Xóa các thông tin bí mật hoặc gỡ ứng dụng nếu bạn không còn cần dùng.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
