---
layout: guide
lang: vi
title: "VPN trên máy tính bảng Amazon Fire"
description: "Kiểm tra máy tính bảng Fire chạy Fire OS 7 hay bản cũ hơn, sau đó cài Workbench VPN hoặc dùng proxy Wi-Fi."
entrance: open
order: 3.7
---

# VPN trên máy tính bảng Amazon Fire

[English](amazon-fire-tablet.md)

Máy tính bảng Amazon Fire không có Google Play, và các bản Fire OS đời cũ quá cũ để chạy Workbench VPN (ứng dụng Android).

## Kiểm tra phiên bản Fire OS

Mở **Settings → Device Options → System Updates** để xem phiên bản Fire OS (xem [danh sách mẫu máy tính bảng của Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (dựa trên Android 11, API 30) đáp ứng yêu cầu phiên bản Android. Ví dụ như Fire 7 (thế hệ 12, 2022), Fire HD 8 (thế hệ 12, 2022 và 2024), Fire HD 10 (thế hệ 13, 2023) và Fire Max 11 (thế hệ 13, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (dựa trên Android 9) cũng dùng được.
- Fire OS 6 (dựa trên Android 7.1) trở về trước: Workbench VPN cần Android 8 trở lên nên không cài được. Hãy dùng proxy Wi-Fi từ [điện thoại](share-from-phone.vi.md) hoặc [máy tính](tv-console-router.vi.md#old-phone), hoặc dùng [bộ định tuyến](home-router.vi.md).

## Cài ứng dụng Android trên Fire OS 7+

1. Mở trình duyệt Silk Browser trên máy tính bảng, vào [trang tải xuống](https://proxyworkbench.com/download.vi.html#android) rồi tải tệp `.apk` bản `ARM64`. Nếu không cài được, hãy thử `ARMv7`.
2. Mở **Settings → Security & Privacy → Apps from Unknown Sources** (hoặc Install unknown apps).
3. Cho phép Silk Browser (hoặc ứng dụng Files dùng để mở tệp `.apk`) cài đặt ứng dụng.
4. Mở tệp `.apk` đã tải rồi chạm **Install**.
5. Quay lại mục cài đặt ở bước 2 và tắt quyền đó đi.
6. Mở Workbench VPN, chạm **Bắt đầu**, sau đó chạm **Kết nối** và xác nhận yêu cầu VPN.

Máy chủ miễn phí thuộc về người lạ, và họ có thể thấy bạn vào những trang web nào. Đừng dùng cho ngân hàng và mật khẩu ([An toàn đến mức nào?](is-it-safe.vi.md)).

## Nếu không hoạt động

- **“There was a problem parsing the package.”** Thường là do máy tính bảng chạy Fire OS 6 trở về trước (Android 7.1 trở về trước), hoặc tệp tải chưa xong. Hãy xóa tệp và kiểm tra phiên bản Fire OS trước.
- Lỗi sai kiến trúc (wrong architecture). Hãy thử tệp `.apk` bản `ARMv7` trên cùng trang tải xuống.
- Cảnh báo nhà phát triển không xác định. Điều này bình thường khi cài ngoài Amazon Appstore. Nếu cảnh báo nhắc đến phần mềm độc hại hoặc vi-rút, hãy dừng lại và không tắt tính năng bảo vệ bảo mật.
- Cần cách khác. Chia sẻ VPN qua proxy Wi-Fi từ [máy tính](tv-console-router.vi.md#old-phone) hoặc [điện thoại Android](share-from-phone.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
