---
layout: guide
lang: vi
title: "VPN tích hợp trên iPhone: làm được gì và không làm được gì"
description: "Vì sao Cài đặt của iPhone hỗ trợ máy chủ IKEv2 riêng nhưng không hỗ trợ VLESS, WireGuard hay danh sách máy chủ mở."
entrance: open
order: 14.9
---

# VPN tích hợp trên iPhone: làm được gì và không làm được gì

[English](iphone-built-in-vpn.md)

Bạn muốn dùng VPN trên iPhone chỉ bằng mục **Cài đặt → VPN** có sẵn của Apple hoặc hồ sơ `.mobileconfig`, mà không cài ứng dụng nào từ App Store.

- **Những gì làm được:** kết nối tới **máy chủ IKEv2 của riêng bạn** (ví dụ strongSwan) bằng cách nhập tay hoặc qua hồ sơ `.mobileconfig`, với mã hóa hiện đại (như AES-256-GCM và SHA2-256), tên đăng nhập và mật khẩu (EAP), chứng chỉ hoặc khóa chia sẻ, MOBIKE và quy tắc On-Demand. iPhone cũng chấp nhận hồ sơ `.mobileconfig` cho DNS mã hóa (`proxy-workbench unblock share --dns`), dù riêng DNS không phải là VPN.
- **Những gì không làm được:** trình khách có sẵn của Apple không hỗ trợ `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` hoặc `WireGuard`. Danh sách máy chủ mở không thể kết nối qua cài đặt VPN tích hợp. Bộ cài máy chủ riêng của Proxy Workbench cài Mihomo chứ không phải IKEv2, nên ứng dụng không tạo sẵn hồ sơ VPN `.mobileconfig`. IKEv2 cũng không ngụy trang lưu lượng và dễ bị chặn trên các mạng lọc giao thức VPN.

1. Nếu bạn đã chạy máy chủ IKEv2 riêng, hãy mở **Cài đặt → Cài đặt chung → Quản lý VPN & Thiết bị → VPN → Thêm cấu hình VPN**, chọn **IKEv2**, nhập Server, Remote ID, Local ID cùng thông tin đăng nhập hoặc chứng chỉ, rồi bật lên.
2. Nếu máy chủ IKEv2 cấp cho bạn tệp `.mobileconfig`, hãy mở tệp trong **Safari** (trình duyệt khác chỉ tải tệp về), chạm **Cho phép**, rồi trong vòng 8 phút mở **Cài đặt → Đã tải về hồ sơ → Cài đặt** ([Apple](https://support.apple.com/102400)).
3. Để dùng danh sách máy chủ mở của chúng tôi hoặc khóa VLESS, Trojan, Shadowsocks hay WireGuard trên iPhone mà không cần máy tính, hãy cài một ứng dụng miễn phí trên App Store thay thế: xem [iPhone của bạn: một cách phù hợp](iphone.vi.md) và [Năm ứng dụng miễn phí cho iPhone](iphone-apps.vi.md).
4. Nếu không thể cài ứng dụng và có máy tính trong cùng mạng Wi-Fi, hãy dùng proxy Wi-Fi một dòng hoặc hồ sơ DNS mã hóa: xem [DNS mã hóa và proxy Wi-Fi](iphone-dns-proxy.vi.md).

## Nếu không hoạt động

- **IKEv2 tích hợp cứ ở trạng thái đang kết nối hoặc bị rớt.** Mạng có thể chặn IKEv2 (UDP 500/4500), hoặc máy chủ dùng thuật toán mã hóa cũ mà iOS mới không còn hỗ trợ. Hãy chuyển sang giao thức ngụy trang trong [Hiddify hoặc Karing](iphone.vi.md).
- **Tệp `.mobileconfig` đã tải bị biến mất.** Hãy cài trong vòng 8 phút tại **Cài đặt → Đã tải về hồ sơ**. Gỡ hồ sơ cũ tại **Cài đặt → Cài đặt chung → Quản lý VPN & Thiết bị**.
- **Chưa chắc cách nào hợp với iPhone của bạn.** Trả lời ba câu hỏi ngắn trong [iPhone của bạn: một cách phù hợp](iphone.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
