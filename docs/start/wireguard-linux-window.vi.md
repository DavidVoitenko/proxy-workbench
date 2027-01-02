---
layout: guide
lang: vi
title: "WireGuard trên Linux có giao diện cửa sổ"
description: "Kết nối tệp .conf của WireGuard hoặc AmneziaWG trong cửa sổ Proxy Workbench trên Linux."
entrance: expert
order: 37
---

# WireGuard trên Linux có giao diện cửa sổ

[English](wireguard-linux-window.md)

Bạn có một tệp `.conf` của WireGuard trên Linux và muốn kết nối từ cửa sổ Proxy Workbench thay vì chạy tay lệnh `wg-quick`.

Proxy Workbench đã hỗ trợ hai cách dùng tệp `.conf` trên Linux: dán nội dung vào cửa sổ **Internet** (hỗ trợ cả WireGuard và AmneziaWG), hoặc đăng ký một hồ sơ tạm thời trong NetworkManager.

1. Mở Proxy Workbench trên Linux rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Mở tệp `.conf` trong trình soạn thảo văn bản và sao chép toàn bộ nội dung (cả `[Interface]` và `[Peer]`). Nếu bạn muốn đọc tệp một lần từ terminal, hãy chạy `proxy-workbench unblock add --file tunnel.conf` và bỏ qua bước 3.
3. Nhấn **Tôi có proxy riêng**, dán nội dung vào ô nhập rồi nhấn **Kiểm tra và kết nối**.
4. Chờ hiện **Bạn đã kết nối**. Để đưa cả các ứng dụng ngoài trình duyệt đi qua WireGuard, hãy mở **Tất cả cách và cài đặt** và bật **Toàn bộ máy tính** (xem [Chọn những gì đi qua VPN](whole-computer.vi.md)).
5. Nhấn **Ngắt kết nối** khi bạn muốn quay lại Internet bình thường.

## Chế độ NetworkManager gốc (không cần dán khóa)

Nếu bạn muốn NetworkManager của Linux tự xử lý đường hầm mà không cần dán khóa vào ô văn bản, hãy khởi động Desktop với `PROXY_WORKBENCH_HOST_VPN=1` (cần NetworkManager, `nmcli`, `busctl` hỗ trợ JSON và PyGObject). Tắt quyền truy cập LAN vào cổng kết nối, mở **Cổng kết nối** → **WireGuard tạm thời**, nhập đường dẫn đầy đủ tới tệp `.conf` (quyền `0400` hoặc `0600`), sau đó nhấn **Xem trước trước khi đăng ký** → **Đăng ký hồ sơ** và **Preview connect** (Xem trước kết nối) → **Kết nối VPN**. Yêu cầu đầy đủ: [hướng dẫn hồ sơ WireGuard](../vpn/wireguard-profile.md) (bằng tiếng Nga).

## Nếu không hoạt động

- **Nội dung không được nhận diện.** Đảm bảo bạn đã sao chép đầy đủ cả `[Interface]` (`PrivateKey`, `Address`) và `[Peer]` (`PublicKey`, `Endpoint`).
- **Mục Toàn bộ máy tính bị ẩn trên Linux.** Cài đặt `polkit` (`pkexec`) rồi khởi động lại Proxy Workbench.
- **WireGuard tạm thời từ chối tệp.** Chạy `chmod 600 file.conf`, tắt quyền truy cập LAN vào cổng kết nối, và xóa các lệnh `PreUp`/`PostUp` hoặc các trường của AmneziaWG. Với AmneziaWG, hãy dùng các bước ở thẻ **Internet** phía trên.
- **Cần giữ bí mật khóa.** Không bao giờ gửi tệp `.conf` hoặc khóa của nó vào khung chat hay báo cáo công khai.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
