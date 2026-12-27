---
layout: guide
lang: vi
title: "VPN trên Chromebook: proxy hoặc ứng dụng Android"
description: "Kết nối Chromebook qua proxy từ điện thoại hoặc máy tính, hoặc cài Workbench VPN qua Linux và ADB trên máy cá nhân."
entrance: open
order: 3.6
---

# VPN trên Chromebook: proxy hoặc ứng dụng Android

[English](chromebook.md)

Bạn muốn dùng VPN trên Chromebook, nhưng ChromeOS không cài tệp `.apk` chỉ bằng cách chạm vào như trên điện thoại Android.

## Cách đơn giản nhất: dùng proxy từ điện thoại hoặc máy tính

Không cần Linux hay các công tắc dành cho nhà phát triển ([cài đặt Wi-Fi trên ChromeOS](https://support.google.com/chromebook/answer/1047420)):

1. Bắt đầu chia sẻ từ [điện thoại Android](share-from-phone.vi.md) hoặc [máy tính](tv-console-router.vi.md) trên cùng mạng Wi-Fi (không phải mạng khách).
2. Trên Chromebook, nhấp vào đồng hồ ở góc dưới bên phải → Cài đặt → Mạng → Wi-Fi → tên mạng của bạn.
3. Mở rộng mục Proxy, chọn Manual proxy configuration (Cấu hình proxy thủ công) và bật Use the same proxy for all protocols (Dùng cùng proxy cho mọi giao thức), hoặc dán liên kết `/proxy.pac` nếu được cung cấp.
4. Nhập **Address** (Địa chỉ) và **Port** (Cổng) hiển thị trên điện thoại Android hoặc máy tính, để trống tên đăng nhập và mật khẩu.
5. Mở một trang web rồi chạm **Cho phép** trên điện thoại Android hoặc máy tính.

Khi dùng xong, hãy chuyển Proxy về lại Direct internet connection (Kết nối Internet trực tiếp), nếu không Chromebook sẽ mất mạng. Chỉ các ứng dụng dùng proxy mới gửi lưu lượng qua đó.

## Cài ứng dụng Android qua Linux và ADB

Trên Chromebook cá nhân (không bị quản lý) hỗ trợ [ứng dụng Android](https://support.google.com/chromebook/answer/7021273) và [Linux](https://support.google.com/chromebook/answer/9145439), bạn có thể cài Workbench VPN qua [gỡ lỗi ADB](https://chromeos.dev/en/android-environment/deploying-apps):

Trước khi bật ADB, hãy sao lưu các tệp trên máy. Tắt ADB về sau có thể cần khôi phục cài đặt gốc (Powerwash).

1. Mở Cài đặt → Developers (Nhà phát triển) → Linux development environment (Môi trường phát triển Linux) rồi chọn Turn on (Bật).
2. Trong Linux development environment, mở Develop Android apps (Phát triển ứng dụng Android) và bật ADB debugging (Gỡ lỗi ADB). Chromebook sẽ khởi động lại.
3. Tải tệp `.apk` từ [trang tải xuống](https://proxyworkbench.com/download.vi.html#android): chọn `x86-64` cho Chromebook dùng chip Intel/AMD, hoặc `ARM64` cho Chromebook dùng chip ARM. Lưu tệp vào mục Linux files (Tệp Linux).
4. Trong cửa sổ dòng lệnh Linux, cài gói `adb` nếu cần. Chạy `adb connect arc`, xác nhận hộp thoại rồi chạy `adb install filename.apk`.
5. Mở Workbench VPN từ trình khởi chạy, chạm **Bắt đầu** rồi **Kết nối**.

Chromebook của trường học hoặc công ty thường chặn cả thay đổi proxy lẫn ADB.

## Nếu không hoạt động

- Tùy chọn ADB bị ẩn hoặc làm mờ. Chromebook do trường học hoặc công ty quản lý sẽ tắt ADB cục bộ; hãy dùng cách qua proxy nếu được phép, hoặc dùng [bộ định tuyến có máy chủ riêng](home-router.vi.md).
- Không cài được ứng dụng. Hãy chắc chắn tệp tải về khớp với bộ xử lý (`x86-64` hoặc `ARM64`).
- Lưu ý về quyền riêng tư. Đừng nhập mật khẩu hay mở ngân hàng qua máy chủ miễn phí của người lạ ([Có an toàn không?](is-it-safe.vi.md)).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
