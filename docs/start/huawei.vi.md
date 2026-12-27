---
layout: guide
lang: vi
title: "VPN trên điện thoại hoặc máy tính bảng Huawei"
description: "Kiểm tra xem thiết bị Huawei chạy EMUI/HarmonyOS 2 đến 4 hay HarmonyOS NEXT (5+) để cài Workbench VPN hoặc dùng proxy."
entrance: open
order: 2.3
---

# VPN trên điện thoại hoặc máy tính bảng Huawei

[English](huawei.md)

Bạn muốn dùng Workbench VPN trên thiết bị Huawei, nhưng chưa rõ tệp `.apk` có cài được không hay bạn cần dùng proxy từ máy tính.

## Kiểm tra khả năng tương thích Android

Vào Cài đặt → Giới thiệu về điện thoại (xem [Hỗ trợ Huawei](https://consumer.huawei.com/en/support/) và [Nhà phát triển Huawei](https://developer.huawei.com/consumer/en/)):

| Phiên bản hệ thống | Có chạy được Workbench VPN không? | Cần làm gì |
| --- | --- | --- |
| EMUI 10 đến 14 | Có, nếu thiết bị hỗ trợ Android 10 trở lên | Cài trực tiếp Workbench VPN theo hướng dẫn bên dưới |
| HarmonyOS 2 đến 4 có hỗ trợ ứng dụng Android | Có, nếu thiết bị hỗ trợ Android 10 trở lên | Cài trực tiếp Workbench VPN theo hướng dẫn bên dưới |
| EMUI 9 trở xuống (Android 9 trở xuống) | Không | Dùng proxy Wi-Fi từ [máy tính](tv-console-router.vi.md#old-phone) hoặc [điện thoại khác](share-from-phone.vi.md) |
| HarmonyOS NEXT / HarmonyOS 5+ | Không | Không chạy tệp `.apk` Android; dùng proxy từ [máy tính](tv-console-router.vi.md), [điện thoại khác](share-from-phone.vi.md) hoặc [bộ định tuyến](home-router.vi.md) |

## Cài đặt trên EMUI 10+ hoặc HarmonyOS 2 đến 4 (Android)

1. Mở [trang tải xuống](https://proxyworkbench.com/download.vi.html#android) rồi tải tệp `.apk` loại `ARM64`.
2. Mở Cài đặt → Bảo mật (hoặc Bảo mật & quyền riêng tư) → Cài đặt khác → Cài đặt ứng dụng từ nguồn bên ngoài, rồi cho phép trình duyệt của bạn.
3. Mở tệp `.apk` đã tải. Nếu HarmonyOS App Guard cảnh báo ứng dụng không từ AppGallery, chỉ tiếp tục nếu bạn tải từ trang chính thức của chúng tôi và đã kiểm tra SHA-256.
4. Mở Workbench VPN, chạm **Bắt đầu**, sau đó chạm **Kết nối** rồi đồng ý với yêu cầu VPN.
5. Tắt lại quyền cài đặt từ nguồn bên ngoài ở bước 2. Tùy chọn, mở Cài đặt → Pin → Khởi chạy ứng dụng, tìm Workbench VPN, tắt Quản lý tự động và giữ bật Chạy trong nền để điện thoại không tự đóng VPN.

Máy chủ miễn phí thuộc về người lạ, họ thấy bạn vào những trang web nào. Tránh mở ngân hàng và nhập mật khẩu trên đó ([Mức độ an toàn ra sao?](is-it-safe.vi.md)).

## Nếu không hoạt động

- Tệp không mở được hoặc báo không tương thích. Thiết bị của bạn có thể chạy HarmonyOS NEXT (5+) hoặc EMUI 9 trở xuống. Hãy dùng proxy Wi-Fi từ [máy tính](tv-console-router.vi.md) hoặc [điện thoại Android](share-from-phone.vi.md), hoặc [bộ định tuyến với máy chủ riêng](home-router.vi.md).
- Hệ thống báo phần mềm độc hại hoặc vi-rút. Dừng lại ngay và đừng bỏ qua cảnh báo; kiểm tra mã SHA-256 của tệp trên trang tải xuống.
- VPN bị ngắt khi tắt màn hình. Kiểm tra cài đặt pin Khởi chạy ứng dụng ở bước 5.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
