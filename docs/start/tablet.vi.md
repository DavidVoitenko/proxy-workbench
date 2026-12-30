---
layout: guide
lang: vi
title: "VPN cho máy tính bảng: Android và iPad"
description: "Cài Workbench VPN trên máy tính bảng Android (Android 10 trở lên) hoặc dùng ứng dụng miễn phí trên App Store với danh sách mở của chúng tôi trên iPad."
entrance: open
order: 3.5
---

# VPN cho máy tính bảng: Android và iPad

[English](tablet.md)

Có, ứng dụng hoạt động trên máy tính bảng. Máy tính bảng Android (Android 10 trở lên) chạy trực tiếp ứng dụng **Workbench VPN** miễn phí của chúng tôi. iPad (iPadOS 15 trở lên) kết nối qua một ứng dụng miễn phí trên App Store với danh sách máy chủ mở của chúng tôi, hoặc qua máy tính hay điện thoại Android.

**Nút cần dùng: Kết nối**

## Trên máy tính bảng Android

Bạn cần Android 10 trở lên và không cần tài khoản.

1. Trên máy tính bảng, mở [trang tải xuống](https://proxyworkbench.com/download.vi.html#android) rồi chạm vào tệp Android (`.apk`). Chọn `ARM64` trước; nếu máy tính bảng từ chối, hãy dùng `ARMv7` (hoặc `x86-64` trên Chromebook hay trình giả lập).
2. Mở tệp đã tải về. Cho phép trình duyệt cài đặt ứng dụng khi được hỏi, rồi chạm **Cài đặt**.
3. Mở **Workbench VPN**, chạm **Bắt đầu**, rồi **Kết nối**.
4. Chọn **Đã hiểu, kết nối** để dùng cả máy chủ miễn phí của người lạ, hoặc **Không dùng máy chủ của người khác** để bỏ qua chúng.
5. Xác nhận yêu cầu cấp quyền VPN của Android ([Google](https://support.google.com/android/answer/9089766)).
6. Đợi hiện **Đã kết nối**, rồi tắt quyền cài đặt ứng dụng không rõ nguồn gốc cho trình duyệt trong cài đặt Android.

Để xem cách xử lý lỗi cài đặt Android (gồm cả **Auto Blocker** trên Samsung), cài qua USB và các tùy chọn khác, xem [Mở trang web bị chặn trên điện thoại Android](phone-android.vi.md#does-not-install).

## Trên iPad

Ứng dụng của chúng tôi không có trên App Store. Thay vào đó, hãy cài một ứng dụng miễn phí của bên thứ ba (không thuộc dự án này) rồi thêm danh sách máy chủ mở của chúng tôi, được kiểm tra cứ 3 giờ một lần:

1. Cài **Hiddify Proxy & VPN** từ [App Store](https://apps.apple.com/app/id6596777532) (nhà phát triển Holistic Resilience, iPadOS 15.5 trở lên). Nếu không có ở khu vực của bạn, hãy cài **Karing** từ [App Store](https://apps.apple.com/app/id6472431552) (nhà phát triển Supernova Nebula LLC, iPadOS 15.0 trở lên).
2. Mở [trang máy chủ](https://proxyworkbench.com/servers.vi.html) trên iPad rồi cuộn tới bảng **Quốc gia**.
3. Trong Hiddify, chạm **Hiddify** ở dòng của bất kỳ quốc gia nào khác quốc gia của bạn, xác nhận **Add profile?** → **OK**, rồi nhấn **Tap to connect**. Trong Karing, chạm **Sao chép liên kết** rồi nhập theo hướng dẫn tại [hướng dẫn cho iPhone và iPad](iphone-without-computer.vi.md#nếu-không-có-hiddify-trong-app-store).
4. Cho phép cấu hình VPN khi iPadOS hỏi ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) rồi đợi hiện **Connected**.

Bạn cũng có thể kết nối iPad [qua máy tính](phone-iphone.vi.md) hoặc [từ điện thoại Android](android-hotspot-vpn.vi.md).

## Điều cần biết

- Máy chủ miễn phí thuộc về người lạ, và chủ của chúng thấy bạn mở trang web nào. Chúng phù hợp để xem trang web và video, không nên dùng cho mật khẩu, ngân hàng hay tài liệu. Xem [Ứng dụng có an toàn không?](is-it-safe.vi.md).
- Để chuyển các máy chủ riêng giữa các thiết bị Android, dùng **Thêm → Chuyển sang điện thoại khác** (cũng dùng được trên máy tính bảng).
- Máy chủ miễn phí xuất hiện rồi biến mất. Để có kết nối ổn định mỗi ngày, hãy thêm [máy chủ của riêng bạn](i-have-a-key.vi.md) hoặc [proxy của riêng bạn](own-proxy.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
