---
layout: guide
lang: vi
title: "Chuyển từ ứng dụng VPN khác"
description: "Đưa các liên kết máy chủ tương thích, gói đăng ký và ngoại lệ trang web vào Proxy Workbench."
entrance: both
order: 4.5
---

# Chuyển từ ứng dụng VPN khác

[English](move-from-another-app.md)

Bạn muốn chuyển sang Proxy Workbench từ ứng dụng VPN hoặc proxy khác và mang theo máy chủ cùng danh sách trang web mà không làm gián đoạn kết nối.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

**Những gì chuyển được:** liên kết (`vless://`, `vmess://`, `ss://` gồm cả Outline, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, `vpn://` từ AmneziaVPN), đăng ký `https://`, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, tệp `.conf` của WireGuard/AmneziaWG, danh sách Base64 và `.pwopen`.

**Những gì không chuyển được:** OpenVPN (`.ovpn`), IKEv2, SoftEther, và các ứng dụng VPN trả phí đóng chỉ đăng nhập bằng email và mật khẩu. Nếu nhà cung cấp có tệp `.conf` WireGuard trong trang tài khoản, bạn có thể nhập tệp đó thay thế.

1. Trong ứng dụng cũ (như Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard hoặc AmneziaVPN), sao chép liên kết máy chủ hoặc URL đăng ký, hoặc xuất tệp cấu hình. Giữ kín các khóa của bạn.
2. Ngắt kết nối và đóng ứng dụng VPN cũ để hai ứng dụng không xung đột với nhau ([Cách tắt hoặc gỡ bất kỳ VPN nào](turn-off-vpn.vi.md)).
3. Mở Proxy Workbench, vào **Internet** rồi nhấn **I have my own proxy** (Tôi có proxy riêng).
4. Dán liên kết hoặc đăng ký `https://`, hoặc nhấn **What else fits → Open the file** (Còn cách nào phù hợp → Mở tệp) để tải tệp `.conf`, YAML hoặc JSON. Trên Android, mở **Thêm → Proxy của tôi**, sau đó dán, chạm **Quét mã QR** hoặc **Mở tệp**.
5. Nhấn **Check and connect** (Kiểm tra và kết nối). Nếu bạn có ngoại lệ trang web đi thẳng (như ngân hàng), hãy thêm trong **All ways and settings → Choose which sites go through the connection → Everything except** (Tất cả cách và cài đặt → Chọn trang web đi qua kết nối → Tất cả ngoại trừ) ([Chọn phần nào đi qua VPN](whole-computer.vi.md)).

## Nếu không hoạt động

- **Ứng dụng không nhận diện được tệp.** Cấu hình `.ovpn`, IKEv2 và SoftEther không được bộ máy của chúng tôi hỗ trợ. Hãy kiểm tra xem nhà cung cấp có xuất định dạng VLESS, Shadowsocks hoặc WireGuard không.
- **Không máy chủ nào phản hồi.** Đảm bảo VPN cũ đã tắt hẳn và khóa của bạn chưa hết hạn ([Kết nối máy chủ riêng của bạn](i-have-a-key.vi.md)).
- **Chuyển chính Proxy Workbench sang máy tính khác.** Hãy dùng hướng dẫn [Chuyển sang máy tính mới](new-computer.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
