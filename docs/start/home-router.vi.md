---
layout: guide
lang: vi
title: "Chuẩn bị tệp cho bộ định tuyến dùng máy chủ VPN riêng"
description: "Tạo cấu hình WireGuard cho sáu dòng bộ định tuyến hoặc cấu hình VLESS cho OpenClash. Kiểm tra tệp ngoại tuyến và giữ cách quay lại."
entrance: open
order: 34.1
---

# Chuẩn bị tệp cho bộ định tuyến dùng máy chủ VPN riêng

[English](home-router.md)

Bạn cần [máy chủ riêng của bạn](own-server.vi.md) và một cấu hình máy khách riêng cho bộ định tuyến. Không dùng chung cùng một cấu hình WireGuard trên điện thoại cùng lúc. Đừng đưa danh sách công khai miễn phí vào bộ định tuyến. Lệnh này chỉ nhận một tệp cục bộ và không thể xác minh ai là chủ máy chủ.

## Chuẩn bị tệp

1. **Lưu bản sao lưu trên máy tính trước.** Ghi lại DNS, tuyến đường, quy tắc thiết bị và cài đặt VPN hiện tại. Giữ kết nối có dây với bộ định tuyến trong lúc thử nghiệm. Dùng tên cấu hình mới.
2. Trên Linux hoặc macOS đã cài Proxy Workbench, lưu cấu hình cá nhân thành `input.conf` trong một thư mục riêng trên máy. Giới hạn là 16 KiB. Dùng tệp thường và không đưa khóa vào dòng lệnh.
3. Chọn một tên trong cột đầu tiên bên dưới. Chẳng hạn với Keenetic, chạy

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Mở `router-kit/steps.txt` trước khi nhập. Chương trình kiểm tra cấu hình ngoại tuyến, ghi tệp nhập với quyền `0600` và không thay đổi bộ định tuyến. Mỗi lần hãy chọn một thư mục mới. Giữ kín thư mục và bản sao lưu.

WireGuard cần tệp máy khách chuẩn gồm một interface, một peer, một địa chỉ IPv4 và `AllowedIPs = 0.0.0.0/0`. Nếu bạn thêm địa chỉ IPv6, hãy đi kèm `::/0`. Cấu hình chỉ dùng IPv4 cũng có thể ghi `::/0` để ngăn lưu lượng IPv6 đi vòng qua đường hầm. Tập lệnh (scripts), miền tìm kiếm (search domains), AmneziaWG và các tuyến chồng lấn sẽ bị từ chối. Chương trình tạo tệp `home.conf` sạch rồi phân tích lại lần nữa. Hãy kiểm tra mẫu bộ định tuyến có hỗ trợ IPv6, DNS và các trường bổ sung hay không trước khi nhập.

VLESS dành cho `openwrt` có [OpenClash](https://github.com/vernesong/OpenClash) và nhân Mihomo tương thích. Lưu một liên kết VLESS duy nhất có kiểm tra chứng chỉ TLS hoặc Reality vào tệp đầu vào. Lệnh tạo ra `home.yaml`. Trong OpenClash, mở **Config Manage → Upload**. Kiểm tra cài đặt định tuyến và DNS trước khi bật. Đây là gói cài riêng cho OpenWrt. Không mục tiêu nào khác trong bảng chấp nhận VLESS với lệnh này.

## Nhập WireGuard ở đâu

Hãy làm theo hướng dẫn của nhà sản xuất cho mẫu máy của bạn. Nếu thiếu máy khách hoặc mục nhập được nêu, hãy dừng lại ở đây.

| Tên | Nhập và định tuyến |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) với [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). Trong Network → Interfaces thêm giao diện WireGuard VPN tên `pwhome`. Chọn Load configuration. Kiểm tra vùng tường lửa, chuyển tiếp (forwarding) và Route Allowed IPs. Tuyến mặc định có thể ảnh hưởng cả nhà. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) với WireGuard. Trong Other connections → WireGuard chọn Import from a file. Kiểm tra [quyền truy cập Internet qua đường hầm](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) và mức ưu tiên kết nối. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) với `wg-import config-file`. Tải `home.conf` lên mục Files, sau đó chạy lệnh nhập trong `steps.txt`. Xóa tệp đã tải lên sau khi nhập. Kiểm tra địa chỉ giao diện, tuyến đường, tường lửa và source NAT. Chỉ nhập tệp thôi thì TV vẫn chưa đi qua VPN. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) với WireGuard Client. Trong VPN → VPN Client chọn WireGuard, nhập tệp rồi đặt quy tắc thiết bị trong VPN Director. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). Trong VPN → WireGuard Client thêm cấu hình thủ công và tải tệp lên. Chọn cấu hình và thiết bị trong VPN Dashboard. |
| `fritzbox` | [FRITZ!OS hỗ trợ nhập WireGuard của nhà cung cấp](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). Trong Internet → Permit Access → VPN (WireGuard) thêm kết nối mạng. Chọn cấu hình có sẵn cho phía từ xa và nhập tệp. Kiểm tra những thiết bị nào sẽ dùng kết nối này. |

## Kiểm tra và hoàn tác

Trước khi bật, hãy kiểm tra DNS, IPv6 và tùy chọn chặn lưu lượng khi đường hầm bị ngắt. Nếu không, bộ định tuyến có thể gửi lưu lượng đi trực tiếp. Nếu có thể, hãy bắt đầu với một thiết bị. [Kiểm tra địa chỉ của nó](check-connection.vi.md) và xác nhận rằng trang mới ngừng tải khi bạn ngắt máy chủ VPN.

Để hoàn tác, xóa quy tắc thiết bị mới, tắt và xóa cấu hình mới, sau đó khôi phục tuyến đường, tường lửa và DNS ban đầu. Trên OpenWrt, lệnh `ifdown pwhome` chỉ dừng đúng giao diện bạn tạo với tên đó. Với OpenClash, dừng ứng dụng rồi khôi phục tệp và chế độ cũ. Trên MikroTik, kiểm tra tên giao diện trước khi tắt. Khôi phục toàn bộ bản sao lưu cũng hoàn lại cả các thay đổi sau đó và khởi động lại bộ định tuyến. Hãy đọc các bước riêng trong `steps.txt` trước.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
