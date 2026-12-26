---
layout: guide
lang: vi
title: "Steam Deck: cập nhật lần đầu và VPN ở chế độ chơi game"
description: "Cập nhật Steam Deck mới qua mạng có VPN và giữ VPN WireGuard hoạt động trong Gaming Mode mà không chỉnh sửa SteamOS."
entrance: open
order: 19.5
---

# Steam Deck: cập nhật lần đầu và VPN ở chế độ chơi game

[English](steam-deck.md)

Steam Deck mới không tải được bản cập nhật đầu tiên trên mạng bị hạn chế, hoặc VPN bị ngắt khi bạn quay lại Gaming Mode.

## Khởi động và cập nhật lần đầu

Màn hình thiết lập ban đầu không có ô proxy, còn điểm phát sóng Android thông thường bỏ qua VPN. Hãy kết nối Steam Deck vào mạng đã có sẵn VPN:

- Một [bộ định tuyến chạy máy chủ của riêng bạn](home-router.vi.md), hoặc [cổng mạng gia đình trên Linux](home-gateway.vi.md).
- Một máy tính Windows chạy Proxy Workbench ở chế độ **Entire computer** (Toàn bộ máy tính) và đã bật chia sẻ Internet cho điểm phát sóng (xem [Xbox](xbox.vi.md)).

Theo [hướng dẫn của Valve](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28), các mẫu LCD được giao ở chế độ bảo quản pin: hãy cắm sạc trong giây lát trước khi bật Deck.

## VPN trong Gaming Mode

Việc thêm hồ sơ WireGuard ở Desktop Mode sẽ lưu hồ sơ đó trong NetworkManager mà không thay đổi các tệp hệ thống chỉ đọc của SteamOS ([Câu hỏi thường gặp về Steam Deck Desktop](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. Nhấn STEAM → Power → Switch to Desktop (bàn di chuột bên phải điều khiển con trỏ; STEAM + X mở bàn phím).
2. Lưu tệp WireGuard `.conf` cho [máy chủ của riêng bạn](i-have-a-key.vi.md) rồi chép vào Steam Deck.
3. Mở System Settings → Connections (hoặc Network) → + → Import VPN connection, chọn tệp `.conf` rồi lưu.
4. Nhấp Connect ở kết nối VPN mới và kiểm tra xem trang web có mở được trong trình duyệt không.
5. Nhấp đúp vào Return to Gaming Mode trên màn hình nền. Kiểm tra xem VPN vẫn bật sau khi chuyển chế độ không. Đừng cho rằng nó sẽ tự giữ nguyên sau khi ngủ hoặc khởi động lại. Để tắt, quay lại Desktop Mode và ngắt kết nối.

Nếu không có máy chủ riêng, bạn có thể đặt proxy HTTP/HTTPS thủ công trong cài đặt mạng ở Desktop Mode bằng **Địa chỉ** và **Cổng** từ tính năng [Chia sẻ VPN trên Android](share-from-phone.vi.md) hoặc từ máy tính. Chỉ những ứng dụng dùng proxy mới gửi lưu lượng TCP qua đó. Trò chơi trực tuyến dùng UDP có thể làm lộ địa chỉ của bạn.

## Nếu không hoạt động

- VPN biến mất sau khi ngủ hoặc cập nhật. Chuyển sang Desktop Mode và kết nối lại hồ sơ WireGuard đã lưu. Đừng cài công cụ VPN bằng `pacman`, vì bản cập nhật SteamOS sẽ xóa các thay đổi cấp hệ thống.
- Mất Internet sau khi ngừng chia sẻ. Tắt proxy thủ công trong cài đặt mạng ở Desktop Mode.
- Bản cập nhật đầu tiên bị treo. Hãy thử dùng bộ chuyển đổi Ethernet cắm dây vào bộ định tuyến có VPN, hoặc chọn máy chủ gần hơn.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
