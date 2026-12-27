---
layout: guide
lang: vi
title: "Chuyển toàn bộ Linux qua một địa chỉ"
description: "Đưa toàn bộ hệ thống Linux đi qua một địa chỉ proxy hoặc máy chủ có bước dùng thử và kiểm tra."
entrance: expert
order: 36
---

# Chuyển toàn bộ Linux qua một địa chỉ

[English](linux-whole-system.md)

Cài đặt proxy của trình duyệt khiến công cụ dòng lệnh, dịch vụ nền và nhiều ứng dụng Linux vẫn đi trực tiếp. Bạn có thể chuyển toàn bộ máy Linux qua một địa chỉ bằng một lệnh có sẵn và bước kiểm tra.

Chế độ bảo vệ đầy đủ (`--device --kill-switch`) chạy bằng quyền root và cần nhân Linux 5.12 trở lên (cùng `systemd` để tự khởi động). Mỗi người dùng giữ khóa riêng, nên hãy giữ `sudo` ở mọi bước.

1. Cài thành phần Mihomo cho root: `sudo proxy-workbench unblock install`.
2. Lưu địa chỉ của bạn (proxy như `socks5://user:pass@host:port`, `http://...`, hoặc liên kết máy chủ như `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, dán dòng đó rồi nhấn Ctrl+D. Với proxy `host:port` thuần không có tiền tố giao thức, hãy thêm `--kind socks5` hoặc `--kind http`.
3. Chạy thử 5 phút trước để mọi thứ tự quay lại bình thường nếu bạn mất kết nối:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   Khi dùng SSH, ứng dụng sẽ tìm và giữ cổng SSH luôn truy cập được. Nếu không tự nhận diện được cổng, hãy thêm `--open-port 22`. Sau khi kiểm tra xong, bỏ `--try-minutes 5` (hoặc thay `--own` bằng `--auto --agree` nếu dùng máy chủ công khai).
4. Trong cửa sổ dòng lệnh thứ hai, kiểm tra trạng thái và địa chỉ thoát đang hiển thị:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Ngắt kết nối bằng `Ctrl+C` hoặc `sudo proxy-workbench unblock down`. Để tự động chạy cùng Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

Trên máy Linux có giao diện đồ họa, bạn có thể bật **Internet → All ways and settings → Entire computer** (Tất cả cách và cài đặt → Toàn bộ máy tính) thay thế (cần `polkit`/`pkexec`; xem [Chọn phần nào đi qua VPN](whole-computer.vi.md)).

## Nếu không hoạt động

- **Đang có một VPN khác chạy (WireGuard, Tailscale).** `--device` sẽ từ chối để không làm đứt đường hầm đó; hãy tắt nó trước hoặc đăng nhập qua SSH trực tiếp.
- **Root báo không có khóa.** Chạy `add` mà không có `sudo` sẽ lưu khóa cho người dùng thường; hãy chạy `sudo proxy-workbench unblock add`.
- **Cần giữ mở một cổng dịch vụ đến.** Thêm `--open-port PORT` (TCP trên chính máy chủ đó; các container Docker vẫn bị công tắc ngắt chặn).
- **Thêm chi tiết.** Xem [Máy chủ Linux không có màn hình](../vpn/linux-server.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
