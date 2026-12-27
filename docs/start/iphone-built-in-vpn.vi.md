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

## VPN Gate

Máy chủ do người lạ vận hành. Họ có thể xem và ghi lại địa chỉ trang web. L2TP/IPsec dùng cách mã hóa cũ và khóa dùng chung mà ai cũng biết.

[Không cần ứng dụng hay App Store](https://proxyworkbench.com/iphone.vi.html#builtin) · Xem lần kiểm tra gần nhất

Xem ngày kiểm tra. Danh sách không tự cập nhật. Tải hồ sơ bằng Safari, mở rồi chạm Cho phép. Mở hồ sơ đã tải về trong Cài đặt. Hồ sơ chưa được ký. Trước khi cài, hãy kiểm tra để chắc chắn chỉ có các kết nối VPN Gate, không có chứng chỉ hay mục quản lý thiết bị.

Trong Cài đặt chung → VPN & Quản lý thiết bị → VPN, chọn máy chủ và bật VPN. Nếu mất kết nối, dữ liệu có thể đi ngoài VPN. Hãy tự chọn máy chủ khác. Để xóa tất cả, mở Proxy Workbench · VPN Gate rồi chạm Xóa cấu hình.

Chọn máy chủ L2TP/IPsec trên [VPN Gate](https://www.vpngate.net/en/) và đọc điều khoản của người vận hành. Thêm cấu hình L2TP trong danh sách VPN, nhập địa chỉ máy chủ và [thông tin đăng nhập](https://www.vpngate.net/en/howto_l2tp.aspx). Chọn có gửi toàn bộ lưu lượng qua VPN hay không rồi lưu.

## IKEv2

[Máy chủ IKEv2 riêng cho thiết bị Apple](iphone-own-server.vi.md)

**Điện thoại và thiết bị khác → iPhone và Apple TV → VPN tích hợp sẵn**

Với máy chủ riêng, bạn nên dùng VPN tích hợp sẵn. Sau khi thiết lập, bạn không cần máy tính này nữa. Chỉ dùng hồ sơ từ máy chủ của bạn. Kiểm tra địa chỉ và chứng chỉ trước khi cài đặt. Chọn hồ sơ IKEv2 ở định dạng XML có dung lượng tối đa 256 KB.

**Hiện mã QR** · Tải một lần qua mạng gia đình trong vòng 5 phút. Giữ kín mã. Mở mã bằng Safari trên cùng mạng. Nếu có cảnh báo, hãy đối chiếu địa chỉ và dấu vân tay của chứng chỉ. Cho phép tải về. Trong vòng 8 phút, mở Cài đặt → Đã tải về hồ sơ → Cài đặt.

**Hủy tải về** · [sing-box](iphone-auto-switch.vi.md)

- **Những gì làm được:** kết nối tới **máy chủ IKEv2 của riêng bạn** (ví dụ strongSwan) bằng cách nhập tay hoặc qua hồ sơ `.mobileconfig`, với mã hóa hiện đại (như AES-256-GCM và SHA2-256), tên đăng nhập và mật khẩu (EAP), chứng chỉ hoặc khóa chia sẻ, MOBIKE và quy tắc On-Demand. iPhone cũng chấp nhận hồ sơ `.mobileconfig` cho DNS mã hóa (`proxy-workbench unblock share --dns`), dù riêng DNS không phải là VPN.
- **Những gì không làm được:** trình khách có sẵn của Apple không hỗ trợ `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` hoặc `WireGuard`.

1. Nếu bạn đã chạy máy chủ IKEv2 riêng, hãy mở **Cài đặt → Cài đặt chung → Quản lý VPN & Thiết bị → VPN → Thêm cấu hình VPN**, chọn **IKEv2**, nhập Server, Remote ID, Local ID cùng thông tin đăng nhập hoặc chứng chỉ, rồi bật lên.
2. Nếu máy chủ IKEv2 cấp cho bạn tệp `.mobileconfig`, hãy mở tệp trong **Safari** (trình duyệt khác chỉ tải tệp về), chạm **Cho phép**, rồi trong vòng 8 phút mở **Cài đặt → Đã tải về hồ sơ → Cài đặt** ([Apple](https://support.apple.com/102400)).
3. Để dùng danh sách máy chủ mở của chúng tôi hoặc khóa VLESS, Trojan, Shadowsocks hay WireGuard trên iPhone mà không cần máy tính, hãy cài một ứng dụng miễn phí trên App Store thay thế: xem [iPhone của bạn: một cách phù hợp](iphone.vi.md) và [Năm ứng dụng miễn phí cho iPhone](iphone-apps.vi.md).
4. Nếu không thể cài ứng dụng và có máy tính trong cùng mạng Wi-Fi, hãy dùng proxy Wi-Fi một dòng hoặc hồ sơ DNS mã hóa: xem [DNS mã hóa và proxy Wi-Fi](iphone-dns-proxy.vi.md).

## Nếu không hoạt động

- **IKEv2 tích hợp cứ ở trạng thái đang kết nối hoặc bị rớt.** Mạng có thể chặn IKEv2 (UDP 500/4500), hoặc máy chủ dùng thuật toán mã hóa cũ mà iOS mới không còn hỗ trợ. Hãy chuyển sang giao thức ngụy trang trong [Hiddify hoặc Karing](iphone.vi.md).
- **Tệp `.mobileconfig` đã tải bị biến mất.** Hãy cài trong vòng 8 phút tại **Cài đặt → Đã tải về hồ sơ**. Gỡ hồ sơ cũ tại **Cài đặt → Cài đặt chung → Quản lý VPN & Thiết bị**.
- **Chưa chắc cách nào hợp với iPhone của bạn.** Trả lời ba câu hỏi ngắn trong [iPhone của bạn: một cách phù hợp](iphone.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
