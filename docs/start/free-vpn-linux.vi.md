---
layout: guide
lang: vi
title: "VPN miễn phí cho Linux không cần đăng ký"
description: "Chạy Proxy Workbench trên Linux qua AppImage, cài đặt một lệnh hoặc CLI, hỗ trợ chọn từng ứng dụng và máy chủ không màn hình."
entrance: open
order: 64
---

# VPN miễn phí cho Linux không cần đăng ký

[English](free-vpn-linux.md)

Proxy Workbench là VPN miễn phí, mã nguồn mở (AGPL-3.0-only) dành cho máy tính và máy chủ Linux, không cần tài khoản và không quảng cáo. Dùng AppImage, trình cài đặt một lệnh hoặc dòng lệnh CLI để đưa trình duyệt, một chương trình hoặc cả máy qua kết nối.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.vi.html">Tải Proxy Workbench</a></p>

## Cách cài đặt và kết nối trên Linux

1. Tải tệp Linux AppImage từ [trang tải xuống](https://proxyworkbench.com/download.vi.html) rồi kiểm tra bằng `sha256sum 'FILE'`. Hoặc cài bằng một lệnh: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([chi tiết](connect.vi.md#one-command)).
2. Nếu dùng trực tiếp tệp AppImage, chạy `chmod u+x 'FILE'` rồi mở tệp. Ứng dụng sẽ mở trong trình duyệt của bạn.
3. Chọn **Internet** ở bên trái rồi nhấn **Connect** (Kết nối).
4. Đọc thông báo lần đầu về máy chủ miễn phí và chọn **Got it, connect** (Đã hiểu, kết nối), hoặc **Only without other people’s servers** (Chỉ không dùng máy chủ của người khác) để bỏ qua chúng.
5. Với công cụ dòng lệnh và các ứng dụng bỏ qua proxy hệ thống, hãy bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md) rồi xác nhận hộp thoại `polkit`/`pkexec`.

Máy chủ miễn phí do người lạ vận hành: tránh dùng cho mật khẩu, ngân hàng và khóa công việc ([Có an toàn không?](is-it-safe.vi.md)). Nếu bạn thích dùng WireGuard có cửa sổ đồ họa, xem [WireGuard trên Linux có cửa sổ](wireguard-linux-window.vi.md).

## Ứng dụng có chạy trên máy chủ Linux không màn hình không?

Có. Với nhân Linux 5.12 trở lên, lệnh `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` chuyển toàn bộ máy chủ qua địa chỉ của bạn và giữ cổng SSH luôn truy cập được. Các bước đầy đủ và thiết lập `systemd`: [Đưa toàn bộ Linux qua một địa chỉ](linux-whole-system.vi.md).

## Có thể chỉ đưa một chương trình Linux qua VPN không?

Có. Trong ứng dụng máy tính, chọn **Only these programs through the VPN** (Chỉ các chương trình này qua VPN) trong **Choose which sites go through the connection → Programs** (Chọn trang web đi qua kết nối → Chương trình) rồi bật **Entire computer** (Toàn bộ máy tính). Trong terminal, thêm `--device --only-app /path/to/program` ([chi tiết](whole-computer.vi.md#chỉ-một-số-chương-trình)).

## Làm sao để gỡ Proxy Workbench sạch sẽ?

Chạy `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` để gỡ ứng dụng và giữ lại dữ liệu của bạn sau khi khôi phục cài đặt proxy hệ thống. Xem [Gỡ ứng dụng](remove-the-app.vi.md) nếu cần dọn dẹp thủ công.

## Nếu không hoạt động

- **Công tắc Entire computer (Toàn bộ máy tính) bị ẩn.** Cài `polkit` (`pkexec` trên một số bản phân phối) rồi khởi động lại ứng dụng.
- **Một VPN khác (WireGuard, Tailscale) đang chạy.** `--device` từ chối ghi đè lên VPN đó; hãy ngắt kết nối VPN kia trước hoặc dùng chế độ chỉ trình duyệt.
- **AppImage không chạy.** Kiểm tra `chmod u+x 'FILE'` và xem hệ thống có hỗ trợ FUSE không, hoặc thử dòng lệnh CLI.
- **Máy chủ miễn phí hay bị rớt mạng.** Với máy chủ hoặc máy làm việc hằng ngày, [máy chủ của riêng bạn](own-server.vi.md) ổn định hơn.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
