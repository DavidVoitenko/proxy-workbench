---
layout: guide
lang: vi
title: "VPN miễn phí cho Mac không cần đăng ký"
description: "Dùng Proxy Workbench trên macOS (Apple Silicon và Intel) không cần tài khoản hay quảng cáo, hỗ trợ Safari và chế độ toàn bộ máy Mac."
entrance: open
order: 62
---

# VPN miễn phí cho Mac không cần đăng ký

[English](free-vpn-mac.md)

Proxy Workbench là VPN miễn phí, mã nguồn mở cho macOS (Apple Silicon và Intel), không cần tài khoản, không quảng cáo và không đăng ký. Mặc định, ứng dụng đặt proxy hệ thống của macOS nên Safari và các trình duyệt khác hoạt động ngay, đồng thời tự khôi phục cài đặt khi bạn ngắt kết nối.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.vi.html">Tải Proxy Workbench</a></p>

## Cách kết nối trên máy Mac

1. Tải tệp `.dmg` cho máy Mac của bạn từ [trang tải xuống](https://proxyworkbench.com/download.vi.html) (hoặc cài qua Terminal: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) và kiểm tra mã SHA-256 trước.
2. Mở tệp ảnh đĩa và kéo Proxy Workbench vào thư mục **Applications**.
3. Khởi động ứng dụng. Nếu macOS báo không thể xác minh ứng dụng, nhấn **Done**, mở **System Settings → Privacy & Security → Security** rồi nhấn **Open Anyway** ([chi tiết](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Chọn **Internet** ở bên trái rồi nhấn **Connect** (Kết nối). Nhập mật khẩu quản trị viên macOS nếu hệ thống hỏi để thay đổi cài đặt proxy.
5. Chờ hiện **You are connected** (Đã kết nối) hoặc **On, without a server** (Đang bật, không dùng máy chủ). Ngắt kết nối trong ứng dụng hoặc từ biểu tượng trên thanh menu cạnh đồng hồ.

Máy chủ miễn phí do người lạ vận hành: đừng mở ngân hàng trực tuyến, nhập mật khẩu hoặc tài liệu công việc qua đó ([Có an toàn không?](is-it-safe.vi.md)). Với các chương trình bỏ qua proxy hệ thống, hãy bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md).

## Vì sao macOS báo không thể xác minh ứng dụng?

Bản dựng cho Mac chưa có chữ ký trả phí của Apple Developer, nên Gatekeeper cảnh báo ngay cả với tệp chính gốc. Thông báo đó không có nghĩa là phát hiện phần mềm độc hại. Hãy kiểm tra mã SHA-256 trên trang tải xuống trước khi nhấn **Open Anyway**.

## Ứng dụng có hoạt động với Safari không?

Có. Ở chế độ mặc định **Browser and most programs** (Trình duyệt và hầu hết chương trình), Proxy Workbench cập nhật cài đặt proxy HTTP và HTTPS của macOS, nên Safari dùng ngay kết nối mà không cần tiện ích trình duyệt ([hướng dẫn Safari trên Mac](safari-mac.vi.md)).

## Có thể chọn từng ứng dụng riêng đi qua VPN trên máy Mac không?

Không. macOS không báo đáng tin cậy cho ứng dụng biết chương trình nào đã mở kết nối, nên danh sách theo từng ứng dụng bị ẩn trên Mac. Thay vào đó, hãy dùng **Everything except** (Tất cả ngoại trừ) hoặc **Only sites from my list** (Chỉ các trang trong danh sách của tôi) dưới mục **Choose which sites go through the connection** (Chọn trang web đi qua kết nối) ([chi tiết](whole-computer.vi.md#chỉ-một-số-trang-web)).

## Nếu không hoạt động

- **Safari vẫn hiện quốc gia cũ của bạn.** Tạm dừng iCloud Private Relay trong cài đặt macOS hoặc bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md) ([hướng dẫn Safari](safari-mac.vi.md)).
- **Không thấy nút Open Anyway.** Hãy mở ứng dụng một lần trước để macOS ghi nhận; nút này sẽ hiện ra trong khoảng một giờ.
- **Không có nút Done.** Máy của bạn dùng macOS 14 trở về trước. Nhấn **Cancel**, giữ phím Control và nhấn vào ứng dụng trong **Applications**, chọn **Open** rồi chọn **Open** lần nữa.
- **Một VPN khác đang chạy.** Ngắt kết nối VPN kia trước, hoặc xem [Đã kết nối nhưng không mở được gì](connected-but-nothing-opens.vi.md).
- **Mất mạng sau khi ứng dụng bị đóng đột ngột.** Mở lại Proxy Workbench để khôi phục cài đặt proxy, hoặc làm theo [Khôi phục mạng sau khi dùng VPN](fix-internet.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
