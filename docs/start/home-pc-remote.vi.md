---
layout: guide
lang: vi
title: "Truy cập máy tính ở nhà từ xa"
description: "Để máy tính ở nhà hoạt động. Thay HOST bằng địa chỉ truy cập được từ bên ngoài. Xem trước không mở cổng. Nếu dùng CGNAT, bạn có thể cần máy chủ trung gian."
entrance: open
order: 34.4
---

# Truy cập máy tính ở nhà từ xa

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

Để máy tính ở nhà hoạt động. Thay HOST bằng địa chỉ truy cập được từ bên ngoài. Xem trước không mở cổng. Nếu dùng CGNAT, bạn có thể cần máy chủ trung gian.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

## 2. CODE → WireGuard

Trên cùng máy tính, thay CODE bằng mã xác nhận trong hai phút. Khi lệnh thứ hai chờ dữ liệu, hãy dán lời mời dùng một lần.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Chỉ gửi riêng hồ sơ máy khách sang thiết bị kia. Áp dụng hồ sơ tiếp theo ở nhà. Thiết lập WireGuard và tường lửa ở cả hai đầu. Kết nối trực tiếp đi ngoài VPN.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Tắt đường hầm. Thay PEER_ID bằng mã thiết bị. Sau khi thu hồi quyền hoặc hết hạn, áp dụng hồ sơ mới ở nhà.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Dùng mạng ở nhà khi đi xa](home-exit.vi.md) · [Chơi Minecraft với bạn bè](minecraft-with-friend.vi.md)

Bạn gặp trục trặc? Hãy hỏi AI hoặc nhắn cho nhóm dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
