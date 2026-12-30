---
layout: guide
lang: vi
title: "VPN miễn phí cho Android không cần đăng ký"
description: "Cài đặt Workbench VPN trên Android 10 trở lên trực tiếp từ tệp APK, không cần tài khoản, không quảng cáo và chỉ xin ít quyền nhất."
entrance: open
order: 63
---

# VPN miễn phí cho Android không cần đăng ký

[English](free-vpn-android.md)

**Workbench VPN** là ứng dụng miễn phí, mã nguồn mở (GPL-3.0) dành cho điện thoại và máy tính bảng chạy Android 10 trở lên. Ứng dụng không đòi tài khoản, không hiện quảng cáo, không cần máy tính và cho phép kết nối chỉ bằng một lần chạm.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.vi.html">Tải Proxy Workbench</a></p>

## Cách cài đặt và kết nối trên Android

1. Trên điện thoại, mở [trang tải xuống](https://proxyworkbench.com/download.vi.html#android) rồi tải tệp `.apk`. Bản `ARM64` phù hợp với hầu hết điện thoại đời mới; thiết bị cũ hơn và một số TV box cần bản `ARMv7`.
2. Mở tệp vừa tải. Cho phép trình duyệt cài đặt ứng dụng khi Android hỏi, rồi chạm **Cài đặt**.
3. Mở **Workbench VPN**, chạm **Bắt đầu**, rồi chạm **Kết nối**. Đọc thông báo về máy chủ miễn phí và chọn **Đã hiểu, kết nối** hoặc **Không dùng máy chủ của người khác**.
4. Xác nhận lời nhắc VPN của Android. Khi thấy **Đã kết nối**, hãy mở trang web hoặc ứng dụng bạn cần.
5. Sau đó, mở phần cài đặt Android, tìm mục “ứng dụng không rõ nguồn gốc” rồi tắt quyền cài ứng dụng cho trình duyệt.

Xem hướng dẫn đầy đủ về **Quốc gia**, **Dùng cho: mọi việc** (Video, Cuộc gọi, Trò chơi, AI), bảo vệ **Kín** và **Hai lớp**, cùng **Chia sẻ VPN**: [hướng dẫn điện thoại Android](phone-android.vi.md). Máy chủ miễn phí thuộc về người lạ: tránh mở ngân hàng và nhập mật khẩu qua đó ([Có an toàn không?](is-it-safe.vi.md)).

## Vì sao ứng dụng là tệp APK thay vì trên Google Play?

Ứng dụng được phát hành trên GitHub Releases dưới dạng tệp APK đã ký kèm mã kiểm tra SHA-256, không có tài khoản cửa hàng và không quảng cáo. Luôn chỉ tải từ trang tải xuống của dự án, đừng tải từ các nhóm trò chuyện. Nếu Android yêu cầu xác minh nhà phát triển cho ứng dụng chưa xác minh, bạn cũng có thể [cài đặt qua cáp USB](phone-android.vi.md#by-cable).

## Ứng dụng cần phiên bản Android và quyền nào?

Ứng dụng cần Android 10 trở lên. Ứng dụng chỉ xin quyền VPN, quyền máy ảnh khi bạn quét mã QR, và quyền tự cài đặt bản cập nhật của chính nó. Ứng dụng không bao giờ xin danh bạ, vị trí, tệp hay tin nhắn ([giải thích về các quyền](android-permissions.vi.md)).

## Làm sao để giữ ứng dụng ngân hàng ngoài VPN?

Mở **Thêm → Ứng dụng nào dùng VPN** rồi tắt ứng dụng ngân hàng trong danh sách. Bạn cũng có thể tìm ứng dụng theo tên và để Android Auto, SMS/RCS hoặc cuộc gọi Wi-Fi đi ngoài VPN.

## Nếu không hoạt động

- **Samsung chặn cài đặt.** Tắt **Auto Blocker** trong **Cài đặt → Bảo mật và riêng tư** trong lúc cài đặt, sau đó bật lại.
- **“There was a problem parsing the package.” (Có sự cố khi phân tích cú pháp gói.)** Kiểm tra **Cài đặt → Giới thiệu về điện thoại**: cần Android 10 trở lên. Điện thoại cũ hơn có thể dùng VPN chia sẻ từ máy tính ([chi tiết](tv-console-router.vi.md)).
- **“App isn’t compatible.” (Ứng dụng không tương thích.)** Thử tệp APK `ARMv7` trên trang tải xuống (hoặc `x86-64` cho Chromebook hoặc trình giả lập).
- **Một VPN khác đang chạy.** Android chỉ cho phép một VPN cùng lúc. Hãy ngắt kết nối ứng dụng kia trước.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
