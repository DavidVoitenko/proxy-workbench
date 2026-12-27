---
layout: guide
lang: vi
title: "VPN miễn phí cho Windows không cần đăng ký"
description: "Cài Proxy Workbench trên Windows 10 hoặc 11 không cần tài khoản hay quảng cáo, kiểm tra tệp tải về và kết nối bằng một nút."
entrance: open
order: 61
---

# VPN miễn phí cho Windows không cần đăng ký

[English](free-vpn-windows.md)

Proxy Workbench là VPN miễn phí, mã nguồn mở dành cho Windows 10 và 11 (64-bit), không cần tài khoản, không quảng cáo và không cần giấy tờ. Nhấn **Connect** (Kết nối), ứng dụng sẽ tìm máy chủ hoặc proxy hoạt động và giữ cho cài đặt trình duyệt dễ dàng khôi phục.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.vi.html">Tải Proxy Workbench</a></p>

## Cách kết nối trên Windows

1. Tải trình cài đặt Windows (hoặc bản nén không cần cài) từ [trang tải xuống](https://proxyworkbench.com/download.vi.html) rồi đối chiếu mã SHA-256 trước khi mở. Bạn cũng có thể dùng PowerShell: `irm https://proxyworkbench.com/install.ps1 | iex` ([chi tiết cài bằng một lệnh](connect.vi.md#one-command)).
2. Chạy tệp. Nếu Windows hiện “Windows protected your PC”, nhấn **More info** rồi nhấn **Run anyway** ([vì sao hệ thống cảnh báo](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Mở Proxy Workbench, chọn **Internet** ở bên trái rồi nhấn **Connect** (Kết nối).
4. Đọc thông báo lần đầu về máy chủ miễn phí: người lạ vận hành chúng và thấy bạn mở trang web nào. Nhấn **Got it, connect** (Đã hiểu, kết nối), hoặc **Only without other people’s servers** (Chỉ không dùng máy chủ của người khác) để bỏ qua chúng.
5. Chờ hiện **You are connected** (Đã kết nối) hoặc **On, without a server** (Đang bật, không dùng máy chủ). Với ứng dụng ngoài trình duyệt, hãy bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md). Nhấn **Disconnect** (Ngắt kết nối) khi dùng xong.

Máy chủ miễn phí thuộc về người lạ: phù hợp cho trang công khai và video, không dùng cho mật khẩu, ngân hàng hay tài liệu công việc ([Có an toàn không?](is-it-safe.vi.md)). Mã nguồn được mở theo giấy phép AGPL-3.0-only.

## Vì sao Windows SmartScreen cảnh báo về trình cài đặt?

Bản dựng cho Windows chưa có chữ ký nhà phát hành trả phí, nên SmartScreen hiện “Unknown publisher” ngay cả với tệp chính gốc. Hãy kiểm tra mã SHA-256 trên trang tải xuống trước, và đừng bao giờ tắt Smart App Control hay cảnh báo của phần mềm diệt virus.

## Ứng dụng có chạy trên Windows 7 hoặc khi bật Smart App Control không?

Proxy Workbench không chạy trên Windows 7; máy tính cũ hơn có thể dùng nhờ kết nối từ một máy mới hơn trên cùng mạng gia đình ([hướng dẫn Windows 7](windows-7.vi.md)). Smart App Control chặn các ứng dụng chưa ký, nên hãy giữ tính năng đó bật và dùng máy tính khác hoặc [điện thoại Android](phone-android.vi.md).

## Có thể chỉ đưa một chương trình Windows qua VPN không?

Có. Trong mục **All ways and settings → Choose which sites go through the connection → Programs** (Tất cả cách và cài đặt → Chọn trang web đi qua kết nối → Chương trình), chọn **Only these programs through the VPN** (Chỉ các chương trình này qua VPN), thêm chương trình rồi bật **Whole computer, every program (VPN)** (Toàn bộ máy tính, mọi chương trình (VPN)) ([chi tiết](one-program.vi.md)).

## Nếu không hoạt động

- **Phần mềm diệt virus xóa `mihomo-`.** Đó là thành phần mạng mã nguồn mở đi kèm ứng dụng. Làm theo [đúng các bước](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) thay vì tắt phần mềm diệt virus.
- **Chỉ trình duyệt dùng VPN.** Bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md) rồi xác nhận hộp thoại xin quyền của Windows.
- **Mất mạng sau khi ứng dụng đóng đột ngột.** Mở lại Proxy Workbench để ứng dụng khôi phục cài đặt proxy, hoặc đọc [Khôi phục mạng sau khi dùng VPN](fix-internet.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
