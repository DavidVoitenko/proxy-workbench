---
layout: guide
lang: vi
title: "iPhone cũ: ứng dụng miễn phí nào cài được trên phiên bản iOS của bạn"
description: "Bảng các ứng dụng miễn phí trên App Store theo phiên bản iOS và cách xử lý trên iPhone chạy iOS 12, 13 hoặc 14."
entrance: open
order: 14.2
---

# iPhone cũ: ứng dụng miễn phí nào cài được trên phiên bản iOS của bạn

[English](iphone-old.md)

Kiểm tra phiên bản iOS của bạn tại **Cài đặt → Cài đặt chung → Giới thiệu** ([Apple](https://support.apple.com/109065)). Trên iOS 15 trở lên, cả năm ứng dụng miễn phí chính trên App Store đều cài được trực tiếp. Trên iOS 12–14, hãy dùng [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197), hoặc kết nối qua máy tính trong cùng Wi-Fi nhà bạn mà không cần cài ứng dụng trên iPhone.

| Phiên bản iOS | Ứng dụng miễn phí (nhà phát triển) | Cần biết |
| --- | --- | --- |
| iOS 15.5 trở lên | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) và mọi ứng dụng iOS 15.0 | [Trang máy chủ](https://proxyworkbench.com/servers.vi.html) có nút **Hiddify** một chạm |
| iOS 15.0 trở lên | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | Dán liên kết đăng ký từ [trang máy chủ](https://proxyworkbench.com/servers.vi.html); xem [bảng năm ứng dụng](iphone-apps.vi.md) |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick hỗ trợ Shadowsocks, Trojan và VMess; [hồ sơ DNS mã hóa](iphone-dns-proxy.vi.md) của chúng tôi cũng dùng được ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 có DNS mã hóa và WARP, nhưng các mạng chặt có thể chặn |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | Hỗ trợ VLESS, VMess, Trojan và Shadowsocks |

Phiên bản iOS tối thiểu và mức giá miễn phí được kiểm tra qua App Store (`itunes.apple.com/lookup`).

## Cách làm trên iOS 12–14

1. Cài đặt [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) hoặc [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+). Ứng dụng có hiển thị hay không tùy thuộc vào quốc gia của tài khoản Apple.
2. Mở [trang máy chủ](https://proxyworkbench.com/servers.vi.html) rồi sao chép liên kết của bất kỳ quốc gia nào trừ quốc gia của bạn, hoặc dán khóa máy chủ riêng. Ứng dụng cũ có thể bỏ qua giao thức mới (như REALITY hoặc Hysteria2), nên hãy ưu tiên các mục VLESS, VMess, Trojan hoặc Shadowsocks thông thường, hoặc máy chủ riêng của bạn.
3. Nếu không cài được ứng dụng nào trên iPhone, hãy dùng cách **Without apps, over this Wi-Fi** (Không cần ứng dụng, qua Wi-Fi này) từ máy tính ([hướng dẫn](phone-iphone.vi.md#2-không-cần-ứng-dụng-qua-wi-fi-này)) hoặc [cổng mạng tại nhà](home-gateway.vi.md) bằng Linux. Cả hai đều hoạt động trên mọi phiên bản iOS có Wi-Fi.

Các ứng dụng này do người khác phát triển và dự án này không kiểm soát. Hãy kiểm tra tên nhà phát triển trên App Store để tránh cài nhầm ứng dụng giả mạo thu phí.

Người lạ vận hành các máy chủ miễn phí này và thấy bạn mở những trang web nào. Đừng nhập mật khẩu hay mở ngân hàng qua các máy chủ này.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
