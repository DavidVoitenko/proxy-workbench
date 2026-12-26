---
layout: guide
lang: vi
title: "Kết nối tập lệnh, tác nhân AI hoặc n8n"
description: "Lấy một proxy đang hoạt động từ địa chỉ nội bộ và chọn cách phù hợp để kết nối sâu hơn."
entrance: proxies
order: 23
---

# Kết nối tập lệnh, tác nhân AI hoặc n8n

[English](api-mcp-n8n.md)

Trang này dành cho người viết tập lệnh (script) hoặc tạo tự động hóa. Tập lệnh của bạn gửi yêu cầu tới ứng dụng trên chính máy tính của bạn để lấy một proxy đang hoạt động. Không có gì bị mở ra ngoài mạng.

Trước tiên hãy [tìm proxy miễn phí](find-free-proxies.vi.md) hoặc [kiểm tra danh sách riêng của bạn](check-my-list.vi.md). Người lạ vận hành proxy miễn phí, nên đừng gửi mật khẩu hoặc dữ liệu riêng tư qua chúng.

**Nút cần nhấn: Copy** (Sao chép)

## Cách làm

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Gateway** (Cổng kết nối) ở bên trái.
2. Mở **More settings** (Cài đặt khác). Ở cuối trang, tìm dòng **API for your programs:** (API cho chương trình của bạn:) rồi nhấn **Copy** (Sao chép).
3. Dán địa chỉ vừa sao chép vào trình duyệt. Bạn sẽ thấy một proxy đang hoạt động. Tải lại trang để lấy proxy khác.
4. Dùng cùng địa chỉ đó trong tập lệnh của bạn:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: The line API for your programs with the button Copy -->

## Khi bạn cần nhiều hơn

- **Chạy kiểm tra và đọc kết quả từ chương trình.** Bật **Advanced mode** (Chế độ nâng cao) ở trên cùng, mở **API Keys** (Khóa API) rồi nhấn **Issue the first key** (Tạo khóa đầu tiên). Khóa bí mật chỉ hiển thị một lần. Sau đó làm theo [hướng dẫn API](../automation/api.md).
- **Tác nhân AI.** Máy chủ MCP nội bộ cho biết có bao nhiêu proxy đang hoạt động và việc kiểm tra đang diễn ra thế nào. Mặc định nó chỉ có quyền đọc cho đến khi bạn cấp thêm quyền. [Hướng dẫn MCP](../automation/mcp-status.md)
- **n8n.** Trên máy chủ n8n của riêng bạn, cài node cộng đồng `n8n-nodes-proxy-workbench`. [Hướng dẫn n8n](../automation/n8n.md)

## Nếu không hoạt động

- **Trình duyệt báo lỗi thay vì hiện proxy.** Có thể lúc đó không có proxy SOCKS5 nào. Hãy đổi `socks5` thành `all` trong địa chỉ hoặc tìm lại.
- **Trình duyệt không mở được địa chỉ.** Proxy Workbench phải đang chạy trên cùng máy tính. Hãy đối chiếu số cổng với số hiển thị trong ứng dụng.
- **API trả về mã 403.** Khóa không có quyền cần thiết. Hãy tạo một khóa khác có quyền đó.
- **Bạn dùng Docker.** Bên trong container, `127.0.0.1` là chính container đó. Xem [hướng dẫn Docker](../automation/docker.md).
- **Các tên ở bên trái khác đi.** **Advanced mode** (Chế độ nâng cao) đang bật. Nhấn vào nút đó ở trên cùng để quay lại giao diện đơn giản như trang này mô tả.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
