---
layout: guide
lang: vi
title: "VPN miễn phí trên iPhone qua Telegram Mini App"
description: "Cách trang iPhone một chạm của chúng tôi hoạt động trong Safari và trong Telegram, vì sao Safari mở trước ứng dụng VPN, và cách xử lý khi Telegram bị chặn."
entrance: open
order: 14.8
---

# VPN miễn phí trên iPhone qua Telegram Mini App

[English](iphone-telegram.md)

Telegram không thể tự bật VPN trên iPhone: Apple chỉ cho phép ứng dụng đã cài đặt làm việc đó. Một Telegram Mini App thậm chí không thể mở trực tiếp ứng dụng khác, vì Telegram chỉ cho phép mở các liên kết `http` và `https` bình thường.

[Trang VPN cho iPhone](https://proxyworkbench.com/iphone.vi.html) của chúng tôi hoạt động cả trực tiếp trong Safari lẫn dưới dạng Telegram Mini App mà không cần máy chủ hay bot phụ trợ.

## Cách kết nối

1. Mở [trang VPN cho iPhone](https://proxyworkbench.com/iphone.vi.html) (hoặc mở từ bot của dự án trong Telegram khi được phát hành).
2. Chọn **Karing**, **Hiddify** hoặc **Happ**, rồi cài từ App Store nếu bạn chưa có.
3. Chọn một quốc gia (tránh quốc gia của bạn) hoặc giữ **All countries**.
4. Chạm **Add to Karing** (hoặc ứng dụng bạn đã chọn).
   - Trong **Safari**, trình duyệt sẽ hỏi mở ứng dụng ngay.
   - Trong **Telegram**, Safari sẽ mở ra trước với một nút bấm. Chạm **Open** ở đó, rồi xác nhận trong hộp thoại hiện lên.
5. Xác nhận thêm danh sách đăng ký (subscription) trong ứng dụng và nhấn kết nối. Lần đầu tiên, iPhone sẽ hỏi cho phép thêm cấu hình VPN: chạm **Cho phép** rồi nhập mật mã của bạn.

Để xem ảnh chụp màn hình từng bước và cách xử lý sự cố cho từng ứng dụng, hãy xem [VPN miễn phí trên iPhone không cần máy tính](iphone-without-computer.vi.md), [bảng năm ứng dụng miễn phí](iphone-apps.vi.md) và [trang chọn cách cho iPhone](iphone.vi.md).

## An toàn và quyền riêng tư

- Người lạ vận hành các máy chủ miễn phí và thấy bạn mở trang web nào. Đừng nhập mật khẩu hoặc mở ngân hàng qua đó.
- **Các ứng dụng do người khác làm.** Kiểm tra tên nhà phát triển trên App Store (Supernova Nebula LLC cho Karing, Holistic Resilience cho Hiddify, Flyfrog LLC cho Happ).
- **Không đọc gì từ Telegram.** Trang của chúng tôi không tải tập lệnh ngoài từ `telegram.org`. Khi mở trong Telegram, trang sẽ xóa ngay dữ liệu khởi chạy Telegram (tên, ID tài khoản và ngôn ngữ) khỏi địa chỉ trang, không bao giờ đọc và không gửi gì cho dự án. GitHub chỉ thấy địa chỉ IP của bạn khi tải trang và danh sách máy chủ, giống như bất kỳ trang web nào.

## Telegram không mở được?

Mini App không thể tải khi chính Telegram bị chặn. Hãy mở trực tiếp [trang VPN cho iPhone](https://proxyworkbench.com/iphone.vi.html) trong Safari, hoặc xem [Proxy miễn phí đang hoạt động cho Telegram](free-telegram-proxy.vi.md) để lấy proxy SOCKS5 miễn phí và cầu nối nội bộ trên máy tính.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
