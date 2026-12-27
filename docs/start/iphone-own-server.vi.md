---
layout: guide
lang: vi
title: "Máy chủ IKEv2 riêng cho thiết bị Apple"
description: "Máy chủ IKEv2 riêng cho thiết bị Apple · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Máy chủ IKEv2 riêng cho thiết bị Apple

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Đối chiếu dấu vân tay với bảng điều khiển của nhà cung cấp. Thay địa chỉ, đường dẫn đến khóa SSH và khóa công khai của máy chủ. Xem các thay đổi trước khi xác nhận cài đặt.

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

Quét mã trên cùng mạng Wi-Fi và giữ kín mã. Kết nối trong cài đặt VPN. Nếu chỉ muốn kết nối thủ công, hãy thêm `--no-always` khi tạo hồ sơ.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Nếu máy chủ IKEv2 cấp cho bạn tệp `.mobileconfig`, hãy mở tệp trong **Safari** (trình duyệt khác chỉ tải tệp về), chạm **Cho phép**, rồi trong vòng 8 phút mở **Cài đặt → Đã tải về hồ sơ → Cài đặt** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

Để thu hồi quyền truy cập của iPhone, hãy ngắt VPN, xóa hồ sơ và chạy lệnh cuối.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[VPN tích hợp trên iPhone: làm được gì và không làm được gì](iphone-built-in-vpn.vi.md) · [VPN tự đổi máy chủ trên iPhone](iphone-auto-switch.vi.md)

Bạn gặp trục trặc? Hãy hỏi AI hoặc nhắn cho nhóm dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
