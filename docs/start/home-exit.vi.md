---
layout: guide
lang: vi
title: "Dùng mạng ở nhà khi đi xa"
description: "Để máy tính ở nhà hoạt động. Thay HOST bằng địa chỉ truy cập được từ bên ngoài. Xem trước không mở cổng. Nếu dùng CGNAT, bạn có thể cần máy chủ trung gian."
entrance: open
order: 34.3
---

# Dùng mạng ở nhà khi đi xa

[English](home-exit.md)

IPv4 đi qua mạng ở nhà. IPv6 có thể đi thẳng. Thiết lập chuyển tiếp, NAT và DNS ở nhà.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Để máy tính ở nhà hoạt động. Thay HOST bằng địa chỉ truy cập được từ bên ngoài. Xem trước không mở cổng. Nếu dùng CGNAT, bạn có thể cần máy chủ trung gian.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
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

[VPN cho cả nhà: máy chơi game, TV, iPhone](home-gateway.vi.md) · [Thiết lập máy chủ riêng của bạn](own-server.vi.md)

Bạn gặp trục trặc? Hãy hỏi AI hoặc nhắn cho nhóm dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
