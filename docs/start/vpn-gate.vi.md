---
layout: guide
lang: vi
title: "VPN Gate và máy chủ công cộng miễn phí"
description: "Proxy Workbench không có sẵn máy chủ VPN Gate, và cách kết nối danh sách máy chủ miễn phí của chúng tôi thay thế."
entrance: open
order: 42
---

# VPN Gate và máy chủ công cộng miễn phí

[English](vpn-gate.md)

Bạn đang tìm máy chủ tình nguyện miễn phí như [VPN Gate](https://www.vpngate.net/) (dự án của Đại học Tsukuba) hoặc muốn mở tệp `.ovpn` của VPN Gate trong Proxy Workbench.

Proxy Workbench **không** bao gồm máy chủ VPN Gate và không mở được tệp `.ovpn`, SoftEther, L2TP/IPsec hay MS-SSTP. Thay vào đó, ứng dụng dùng danh mục máy chủ công cộng miễn phí riêng (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 và các loại khác), được cập nhật mỗi 3 giờ trên [trang máy chủ trực tiếp](https://proxyworkbench.com/servers.vi.html).

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench, vào **Internet** rồi nhấn **Connect** (Kết nối). Cho phép dùng máy chủ miễn phí một lần bằng nút **Got it, connect** (Đã hiểu, kết nối).
2. Cần Nhật Bản hoặc quốc gia khác? Nhấn **Country** (Quốc gia) (trên Android: **Quốc gia**), nhập tên quốc gia hoặc `JP`, rồi chọn quốc gia đó ([Chọn quốc gia](choose-country.vi.md)).
3. Để xem quốc gia nào đang phản hồi ngay lúc này, hãy kiểm tra [trang máy chủ](https://proxyworkbench.com/servers.vi.html).
4. Nếu bạn cần riêng các máy chủ chuyển tiếp SoftEther, OpenVPN hoặc L2TP/IPsec của VPN Gate, hãy tải trực tiếp từ [vpngate.net](https://www.vpngate.net/) và dùng ứng dụng khách hỗ trợ các giao thức đó.

Cả máy chủ tình nguyện VPN Gate lẫn máy chủ công cộng miễn phí của chúng tôi đều do người lạ vận hành, họ có thể thấy bạn mở trang web nào. Không bao giờ dùng chúng cho mật khẩu hoặc ngân hàng trực tuyến ([Có an toàn không?](is-it-safe.vi.md)).

## Nếu không hoạt động

- **Tệp `.ovpn` bị từ chối.** Proxy Workbench không hỗ trợ OpenVPN hay SoftEther. Hãy dùng máy chủ miễn phí tích hợp sẵn, hoặc mở tệp cấu hình VPN Gate trong ứng dụng khách được khuyến nghị của dự án đó.
- **Không có máy chủ hoạt động ở quốc gia bạn muốn.** Nhấn **Search for more** (Tìm thêm) (trên Android: **Tìm tiếp**), hoặc chọn một quốc gia lân cận đang phản hồi.
- **Bạn cần máy chủ ổn định mỗi ngày.** Máy chủ miễn phí luôn thay đổi, lúc có lúc không; hãy cân nhắc [máy chủ riêng của bạn](own-server.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
