---
layout: guide
lang: vi
title: "Điều khiển Proxy Workbench từ terminal"
description: "Kết nối, kiểm tra trạng thái và trang web, rồi ngắt kết nối mà không cần mở cửa sổ ứng dụng."
entrance: expert
order: 35
---

# Điều khiển Proxy Workbench từ terminal

[English](terminal-control.md)

Bạn muốn kết nối, kiểm tra xem một trang web có mở được không và ngắt kết nối từ terminal mà không mở cửa sổ ứng dụng, hoặc điều khiển một kết nối đang chạy sẵn.

Với gói Python, lệnh là `proxy-workbench`. Với bộ cài đặt Windows, lệnh là `proxy-workbench-cli`.

1. Cài thành phần kết nối một lần nếu chưa có: `proxy-workbench unblock install`. Nếu việc tải xuống bị chặn, hãy truyền tệp nén Mihomo đã lưu hoặc tệp `.pwopen` bằng `--file FILE`.
2. Tùy chọn: lưu khóa hoặc proxy riêng của bạn bằng `proxy-workbench unblock add` (dán dòng rồi nhấn Ctrl+D) hoặc `proxy-workbench unblock add --file FILE`. Bỏ qua bước này nếu dùng chế độ tự động.
3. Kết nối và giữ terminal này mở:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Thêm `--agree` để cho phép máy chủ công cộng mà không hỏi lại, hoặc dùng `--own` nếu chỉ muốn dùng khóa riêng của bạn. Bỏ `--system-proxy` để chỉ nhận proxy nội bộ `127.0.0.1:PORT` (HTTP và SOCKS5). Thêm `--try-minutes 5` để tự ngắt kết nối sau năm phút.
4. Trong terminal thứ hai, kiểm tra trạng thái và trang web:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Nếu không ghi tên trang web, lệnh `check` sẽ kiểm tra các dịch vụ AI.
5. Ngắt kết nối bằng cách nhấn `Ctrl+C` trong terminal đầu tiên, hoặc chạy `proxy-workbench unblock down` từ một terminal khác.
6. Khi dùng cho script, hãy thêm `--json` vào `up`, `status`, `check` hoặc `down`.

## Nếu không hoạt động

- **Thiếu thành phần (`core_missing`).** Chạy `proxy-workbench unblock install` trước, hoặc thêm `--archive FILE` vào `up`.
- **Chưa lưu khóa nào.** Chạy `proxy-workbench unblock add` hoặc truyền `--auto --agree` vào `up`.
- **Terminal khác không thấy kết nối.** Truyền cùng một `--data FOLDER` cho cả hai lệnh.
- **Cài đặt mạng vẫn bị đổi sau khi ứng dụng gặp sự cố.** Chạy `proxy-workbench unblock recover`.
- **Thêm tùy chọn.** Xem [Tất cả về kết nối](../vpn/connection-control.md) và [Máy chủ Linux không có màn hình](../vpn/linux-server.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
