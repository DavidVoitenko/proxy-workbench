---
layout: guide
lang: vi
title: "Sửa Internet sau khi dùng VPN"
description: "Tìm xem VPN đã tắt hoặc đã gỡ để lại gì trên Windows, macOS hoặc Linux, khôi phục cài đặt khi bạn đồng ý và tra mã lỗi VPN trên Windows."
entrance: both
order: 6.5
---

# Sửa Internet sau khi dùng VPN

[English](fix-internet.md)

Bạn đã tắt hoặc gỡ một VPN và các trang web ngừng mở. Có thể chương trình khác đã để lại proxy hoặc địa chỉ DNS. Để tắt hoặc gỡ ứng dụng VPN trước, xem [Cách tắt hoặc gỡ mọi VPN](turn-off-vpn.vi.md).

**Thẻ cần dùng: Fix internet after a VPN (Sửa Internet sau khi dùng VPN)**

## 1. Kiểm tra không thay đổi

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

Mở thẻ **Fix internet after a VPN** (Sửa Internet sau khi dùng VPN) rồi nhấn **Inspect** (Kiểm tra). Việc kiểm tra chỉ diễn ra trên máy tính của bạn, không thay đổi gì và không mở trang web nào.

Công cụ kiểm tra:
- Proxy hệ thống và chọn proxy tự động (PAC hoặc WPAD) trên Windows, macOS và Linux.
- Địa chỉ DNS, bao gồm địa chỉ trỏ tới `127.0.0.1` hoặc địa chỉ không dùng được khi không có dịch vụ DNS nào đang chạy.
- Tuyến mặc định và bộ điều hợp mạng do ứng dụng VPN để lại.
- Dịch vụ chạy nền từ các công cụ VPN và proxy phổ biến.
- Biến môi trường proxy (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Proxy dịch vụ Windows (WinHTTP) và quy tắc DNS Windows (NRPT).
- Ứng dụng khởi động cùng máy và tác vụ lên lịch có thể tự bật lại proxy.

Tên ứng dụng hiện cạnh mỗi dòng chỉ là gợi ý. Nguyên nhân thật có thể khác.

## 2. Sửa khi bạn đồng ý và Hoàn tác

Sau khi kiểm tra, ứng dụng hiện danh sách các thay đổi an toàn có thể làm. Không mục nào được chọn sẵn thay bạn.

1. Đọc danh sách và chỉ đánh dấu các bước bạn muốn.
2. Nhấn **Apply selected** (Áp dụng mục đã chọn). Trước mỗi bước, ứng dụng lưu giá trị cũ vào `~/.proxy-workbench/repair/undo.json`.
3. Để đưa cài đặt về như cũ, nhấn **Inspect** (Kiểm tra), đánh dấu các bước đã lưu rồi nhấn **Undo** (Hoàn tác).

Chạy kiểm tra lại không bao giờ làm hỏng bản sao lưu đã lưu. Nếu một công cụ bên ngoài đổi cài đặt sau khi bạn sao lưu, ứng dụng sẽ giữ nguyên cả cài đặt lẫn bản sao lưu.

**Máy tính công ty hoặc máy bị quản lý.** Nếu có chính sách nhóm, hồ sơ MDM hoặc quy tắc NRPT, thẻ này chỉ chuyển sang chế độ xem kiểm tra. Hãy hỏi quản trị viên của bạn.

**Chính Proxy Workbench.** Nếu kết nối, chế độ bảo vệ hoặc khôi phục của ứng dụng đang hoạt động, thẻ này chỉ kiểm tra để tránh xung đột với quy trình khôi phục riêng. Để gỡ mọi thứ Proxy Workbench đã đặt, xem [Gỡ ứng dụng](remove-the-app.vi.md).

## 3. Proxy tự bật lại

Một số chương trình tự bật lại proxy hệ thống khi đăng nhập hoặc theo hẹn giờ. Công cụ kiểm tra sẽ đánh dấu:
- **Windows:** Mục khởi động và tác vụ lên lịch đang bật có tên hoặc lệnh nhắc đến việc ghi proxy hoặc VPN (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty`, hoặc `reg add`).
- **macOS:** Tệp plist đang bật trong `~/Library/LaunchAgents`.
- **Linux:** Tệp `.desktop` đang bật trong `~/.config/autostart`.

Dòng được đánh dấu là ghi proxy nghĩa là lệnh có vẻ đang đổi cài đặt proxy. Hãy mở Startup, Task Scheduler, Login Items hoặc cài đặt tự khởi động của máy, tìm tên đó rồi tắt thiết lập proxy tự động bên trong chương trình.

## 4. WSL 2 và Docker

Hai cài đặt này được tách riêng và chỉ áp dụng khi bạn đánh dấu chọn.

- **WSL 2 (Windows 11 bản dựng 22621 trở lên):** thêm `dnsTunneling=true` và `autoProxy=true` dưới `[wsl2]` trong `~/.wslconfig`, giữ nguyên chú thích, kiểu xuống dòng và các mục khác. Hãy lưu công việc và khởi động lại WSL sau khi áp dụng hoặc hoàn tác.
- **Docker:** tạo tệp `~/.proxy-workbench/repair/docker-proxy.list` cho `docker run --env-file`, trỏ tới `http://host.docker.internal:<port>`. Ứng dụng không bao giờ mở thông tin đăng nhập Docker. Trên Linux Engine, thêm `--add-host=host.docker.internal:host-gateway`. Nếu bạn đặt `DOCKER_HOST`, `DOCKER_CONTEXT` hoặc `DOCKER_CONFIG`, hãy kiểm tra trực tiếp các thiết lập đó trong Docker.

## 5. Mã lỗi VPN trên Windows

Nhập mã lỗi vào ô **Windows VPN error code** (Mã lỗi VPN Windows) trong thẻ sửa lỗi, hoặc chạy lệnh ngoại tuyến sau:

```sh
proxy-workbench diagnose vpn-error 809
```

Các mã được hỗ trợ:

- **628:** Máy chủ đã ngắt kết nối. Mở **Cài đặt → Mạng và Internet → VPN**. Chọn kết nối, kiểm tra địa chỉ và loại VPN với nhà cung cấp rồi thử lại.
- **691:** Đăng nhập bị từ chối. Trong VPN, chọn kết nối → **Advanced options** (Tùy chọn nâng cao) → **Clear sign-in info** (Xóa thông tin đăng nhập). Nhập lại thông tin của bạn. Nếu vẫn lỗi, hãy hỏi quản trị viên về quyền truy cập.
- **720:** Đàm phán giao thức mạng thất bại. Nhấn Win+R, nhập `ncpa.cpl` rồi mở thuộc tính VPN → **Networking**. Kiểm tra xem giao thức IPv4 hoặc IPv6 nhà cung cấp yêu cầu đã được bật chưa.
- **789:** Đàm phán bảo mật L2TP/IPsec thất bại. Mở thuộc tính VPN → **Security** → **Advanced settings**. Xác minh phương thức xác thực, chứng chỉ hoặc khóa chia sẻ với quản trị viên.
- **806:** Máy chủ đã phản hồi nhưng đường hầm thất bại. Với PPTP, nhờ quản trị viên kiểm tra GRE (giao thức 47). Trong cài đặt VPN, chọn loại khác nếu nhà cung cấp hỗ trợ.
- **809:** Máy chủ VPN không phản hồi kịp thời gian. Mở VPN → **Advanced options** (Tùy chọn nâng cao) → **Edit** (Chỉnh sửa) và kiểm tra địa chỉ. Với IPsec, nhờ quản trị viên kiểm tra cổng UDP 500 và 4500.
- **868:** DNS không phân giải được tên máy chủ. Mở VPN → **Advanced options** (Tùy chọn nâng cao) → **Edit** (Chỉnh sửa) và kiểm tra tên. Nếu đúng, nhấn **Inspect** (Kiểm tra) trong thẻ sửa lỗi rồi kiểm tra DNS.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
