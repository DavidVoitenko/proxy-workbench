---
layout: guide
lang: vi
title: "Fire TV Stick: cài ứng dụng VPN của chúng tôi"
description: "Cài Workbench VPN trên Fire TV chạy Fire OS 7 trở lên, điều khiển bằng điều khiển từ xa và gỡ cài đặt."
entrance: open
order: 20.6
---

# Fire TV Stick: cài ứng dụng VPN của chúng tôi

[English](fire-tv.md)

**Nút cần nhấn: Kết nối**

## Có phù hợp với Fire TV của tôi không

Mở Settings → My Fire TV (hoặc Device & Software) → About rồi xem phiên bản hệ thống.

- **Fire OS 7 trở lên:** có thể cài ứng dụng. Theo [danh sách của Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html), các thiết bị này gồm Fire TV Stick 4K (2023), 4K Max (2023) và 4K Plus (2025). Nhóm này gồm Stick thế hệ 3, Stick Lite và 4K Max đời đầu.
- **Fire OS 6 trở xuống:** không cài được vì ứng dụng cần Android 8 còn [Fire OS 6 là Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** tệp Android của chúng tôi không cài được ở đây. Ví dụ như 4K Select và các bản Stick năm 2026, xem [danh sách](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Nếu không tương thích, hãy dùng cáp HDMI từ máy tính hoặc [bộ định tuyến có máy chủ riêng](tv-console-router.vi.md#dành-cho-người-có-kinh-nghiệm-bộ-định-tuyến).

## Cài ứng dụng Android của chúng tôi

1. Mở Settings → My Fire TV → About, chọn tên thiết bị rồi nhấn nút giữa 7 lần. Mục Developer Options sẽ hiện ra.
2. Trong Amazon Appstore, cài một ứng dụng cho phép tải tệp theo địa chỉ, chẳng hạn Downloader.
3. Trong Developer Options, [cho phép ứng dụng từ nguồn không xác định](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (hoặc Install unknown apps) cho ứng dụng đó.
4. Trong ứng dụng đó, mở [trang tải xuống](https://proxyworkbench.com/download.vi.html) rồi tải tệp `android-armv7.apk` ([chọn tệp nào](../phone/personal-vpn-android.md#which-file-to-take)). Nếu Fire TV từ chối, hãy lấy `android-arm64.apk`.
5. Cài đặt, mở **Workbench VPN**, rồi tắt lại quyền ở bước 3.
6. Nhấn **Kết nối**, chọn **Đã hiểu, kết nối** (gồm cả máy chủ của người lạ) hoặc **Không dùng máy chủ của người khác**, rồi đồng ý yêu cầu VPN.

Đừng nhập mật khẩu hoặc mở ngân hàng qua máy chủ của người lạ.

## Dùng điều khiển từ xa trong ứng dụng Android

- Các phím mũi tên di chuyển khung sáng, nút giữa để chọn, nút Back để quay lại trang trước.
- Nhấn xuống dưới hàng cuối cùng để chọn **Trang chủ**, **Quốc gia** và **Thêm**.
- TV không có camera nên không quét được mã QR máy chủ riêng tại đây.
- Nếu ứng dụng báo Android không hiện cửa sổ cấp quyền thì VPN không thể khởi động. Hãy tắt VPN khác đang đặt là luôn bật; nếu vẫn không được, hãy dùng cáp hoặc bộ định tuyến.

## Gỡ ứng dụng

Nhấn **Ngắt kết nối**, sau đó trên Fire TV mở Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
