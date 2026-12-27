---
layout: guide
lang: vi
title: "Xbox qua VPN: điểm phát sóng, cáp hoặc bộ định tuyến"
description: "Xbox không có cài đặt proxy. Các cách dùng được: điểm phát sóng Windows, cáp từ máy tính hoặc bộ định tuyến."
entrance: open
order: 19
---

# Xbox qua VPN: điểm phát sóng, cáp hoặc bộ định tuyến

[English](xbox.md)

Xbox Series X|S và Xbox One không có cài đặt proxy trong menu mạng. Trong mục **Settings → General → Network settings → Advanced settings** (Cài đặt → Chung → Cài đặt mạng → Cài đặt nâng cao) chỉ có IP, DNS, địa chỉ MAC thay thế, cổng thay thế và thẻ QoS. Bạn không thể nhập địa chỉ và cổng từ điện thoại hoặc máy tính. Hãy dùng máy tính Windows bật VPN cho toàn bộ máy tính, hoặc dùng bộ định tuyến.

**Những gì bạn cần:** Xbox Series X|S hoặc Xbox One, cùng máy tính Windows chạy Proxy Workbench hoặc bộ định tuyến có máy chủ riêng của bạn.

**Nút cần dùng: Toàn bộ máy tính**

## Điểm phát sóng di động trên máy tính Windows

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench trên Windows rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download). Nhấn **Connect** (Kết nối).
2. Mở **All ways and settings** (Tất cả cách và cài đặt) rồi bật **Entire computer** (Toàn bộ máy tính). Nhấn **Yes** khi Windows hỏi quyền và chờ dòng **All browsers and apps** (Tất cả trình duyệt và ứng dụng). Xem [chọn những gì đi qua VPN](whole-computer.vi.md).
3. Trong Windows, mở **Cài đặt → Mạng và Internet → Điểm phát sóng di động**. Chọn kết nối Internet muốn chia sẻ, chọn Wi-Fi, ghi lại tên mạng và mật khẩu rồi bật **Điểm phát sóng di động**.
4. Trên Xbox, nhấn nút Xbox, mở **Profile & system → Settings → General → Network settings** (Hồ sơ và hệ thống → Cài đặt → Chung → Cài đặt mạng) rồi kết nối vào mạng Wi-Fi Windows đó.

Trên một số phiên bản Windows, Điểm phát sóng di động chia sẻ trực tiếp bộ điều hợp Wi-Fi hoặc Ethernet vật lý thay vì đường hầm VPN. Hãy kiểm tra xem cửa hàng hoặc ứng dụng Xbox có nhận ra quốc gia VPN không; nếu Xbox vẫn hiện địa chỉ hoặc vùng bình thường của bạn, hãy dùng cách cắm cáp Ethernet hoặc bộ định tuyến bên dưới.

## Cáp Ethernet từ máy tính Windows

1. Nối Xbox với máy tính Windows bằng cáp Ethernet. Giữ bật **Entire computer** (Toàn bộ máy tính) trong Proxy Workbench.
2. Trên Windows, nhấn Win+R, gõ `ncpa.cpl` rồi nhấn Enter. Mở **Thuộc tính** (Properties) của bộ điều hợp mạng VPN đang hoạt động, vào thẻ **Chia sẻ** (Sharing), cho phép người dùng mạng khác kết nối qua kết nối Internet của máy tính này rồi chọn bộ điều hợp Ethernet đang nối với Xbox.
3. Trên Xbox, mở **Profile & system → Settings → General → Network settings → Advanced settings** (Hồ sơ và hệ thống → Cài đặt → Chung → Cài đặt mạng → Cài đặt nâng cao). Giữ cài đặt IP và DNS ở chế độ **Automatic** (Tự động).

## Bộ định tuyến

Đây là cách ổn định nhất cho Xbox và máy tính có thể tắt. Bạn cần [máy chủ của riêng bạn](i-have-a-key.vi.md). Trong Proxy Workbench, mở **All ways and settings → Connect a phone, a TV, a console or a router** (Tất cả cách và cài đặt → Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến) → **Router** (Bộ định tuyến) rồi lưu tệp cho WireGuard hoặc OpenClash. Xem [TV, máy chơi game hoặc bộ định tuyến](tv-console-router.vi.md) và [cài đặt bộ định tuyến](../phone/other-devices.md#router).

Nếu bạn có máy tính Linux luôn bật nối với bộ định tuyến bằng cáp Ethernet và có Docker, bạn cũng có thể dùng [VPN cho cả ngôi nhà](home-gateway.vi.md): trỏ IP, Gateway và DNS của Xbox về container đó mà không cần chỉnh bộ định tuyến. Với trò chơi trực tuyến và trò chuyện thoại qua UDP, máy chủ riêng vẫn tốt hơn máy chủ miễn phí.

## Xbox Cloud Gaming

Theo [yêu cầu của Microsoft](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming), chơi game trên đám mây cần tốc độ tải xuống tối thiểu 20 Mbps (tối đa 18 Mbps cho 1080p và tối đa 30 Mbps cho 1440p), độ trễ thấp và ít mất gói tin qua cáp Ethernet hoặc Wi-Fi 5 GHz. Trên máy tính, kiểm tra [Tốc độ và địa chỉ](check-connection.vi.md); trên Android, mở **Thêm → Trò chơi và cuộc gọi** và **Thêm → Tốc độ và địa chỉ** ([Android](phone-android.vi.md)). Máy chủ miễn phí hiếm khi giữ được luồng ổn định; hãy dùng [máy chủ của riêng bạn](i-have-a-key.vi.md).

## Cách kiểm tra xem đã hoạt động chưa

Chạy **Test network connection** (Kiểm tra kết nối mạng) trên Xbox rồi mở cửa hàng hoặc ứng dụng video: nó phải nhận ra quốc gia VPN.

## Lưu lượng nào đi qua và cách quay lại như cũ

- Qua đường hầm Windows hoặc bộ định tuyến, cửa hàng, video và tệp tải xuống đi qua VPN; trò chơi trực tuyến và thoại qua UDP hoạt động tốt nhất khi dùng máy chủ riêng trên bộ định tuyến.
- Khi xong, tắt Điểm phát sóng di động hoặc chia sẻ Internet trên Windows rồi kết nối lại Xbox với Wi-Fi gia đình.

## Nếu không hoạt động

- **Xbox thấy địa chỉ bình thường của bạn.** Điểm phát sóng di động Windows đã bỏ qua VPN: hãy dùng cáp Ethernet chia sẻ hoặc bộ định tuyến.
- **Không chơi trực tuyến hoặc gọi thoại được.** Thường do UDP hoặc NAT trên máy chủ miễn phí: hãy thử máy chủ khác hoặc dùng máy chủ riêng trên bộ định tuyến.
- **Không có mạng sau khi rút cáp.** Kết nối lại Xbox với Wi-Fi gia đình ở chế độ IP và DNS tự động.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
