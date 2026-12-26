---
layout: guide
lang: vi
title: "TV Samsung và LG qua VPN"
description: "Không cài được ứng dụng VPN của chúng tôi lên Tizen hay webOS. Hãy dùng cổng mạng gia đình, hoặc máy tính hay điện thoại đặt cạnh TV."
entrance: open
order: 20.3
---

# TV Samsung và LG qua VPN

[English](tv-samsung-lg.md)

TV Samsung chạy Tizen và TV LG chạy webOS. Không thể cài ứng dụng của chúng tôi lên đó. Cài đặt mạng của TV cho phép nhập địa chỉ, mặt nạ mạng, cổng và DNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), nhưng không có mục HTTP proxy, nên không thể nhập địa chỉ và cổng từ chương trình của chúng tôi.

## Qua cổng mạng gia đình

**Những gì bạn cần:** một máy tính Linux luôn bật và kết nối với bộ định tuyến bằng cáp. Hãy [thiết lập cổng mạng](home-gateway.vi.md) trước; trang đó sẽ hiện bốn dãy số để nhập vào TV.

1. Samsung: mở **Settings → General** (hoặc **Connection**) **→ Network → Network Status → IP Settings** (Cài đặt → Tổng quát / Kết nối → Mạng → Trạng thái mạng → Cài đặt IP). Đặt cài đặt IP và cài đặt DNS sang nhập thủ công.
2. LG chạy webOS 6 trở lên: mở **All Settings → General → Network** (Tất cả cài đặt → Cài đặt chung → Mạng), chọn kết nối dây hoặc Wi-Fi rồi chọn **Edit** (Chỉnh sửa; với Wi-Fi chọn **Advanced Wi-Fi Settings**). Tắt **Set Automatically** (Đặt tự động). Trên các mẫu cũ hơn, bắt đầu từ **All Settings → Network** hoặc **Connection**.
3. Nhập địa chỉ IP, mặt nạ mạng con, cổng và DNS từ cổng mạng rồi kết nối.
4. Để quay lại như cũ, đặt mọi thứ về tự động.

Cũng nên [kiểm tra IPv6](home-gateway.vi.md#kiểm-tra-ipv6) trên bộ định tuyến, nếu không một phần lưu lượng sẽ đi ngoài VPN.

<a id="through-a-windows-computer"></a>

## Qua máy tính Windows

TV kết nối vào mạng Wi-Fi do chính máy tính phát ra.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Trong Proxy Workbench, chọn **Internet**, nhấn **Connect** (Kết nối), mở **All ways and settings** (Tất cả cách và cài đặt) rồi bật **Entire computer** (Toàn bộ máy tính). Nhấn **Yes** khi Windows hỏi.
2. Trong Windows, mở **Cài đặt → Mạng và Internet → Điểm phát sóng di động** rồi bật tính năng này.
3. Trên TV, kết nối vào mạng Wi-Fi đó.

Một số phiên bản Windows chia sẻ kết nối thông thường và bỏ qua VPN. Nếu TV vẫn hiện quốc gia bình thường của bạn, hãy dùng cổng mạng hoặc [cáp từ máy tính](xbox.vi.md#cáp-ethernet-từ-máy-tính-windows).

## Hiển thị màn hình máy tính hoặc điện thoại

Khi đó video phát trên thiết bị của bạn qua VPN của thiết bị, còn TV chỉ hiển thị hình ảnh.

- Đơn giản nhất là nối cáp HDMI từ máy tính.
- Không dùng cáp: trên Windows nhấn [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), trên Mac dùng [phản chiếu màn hình](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), trên điện thoại xem hướng dẫn [phản chiếu của Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) hoặc [phản chiếu của LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). Không phải mẫu nào cũng hỗ trợ đầy đủ các cách này.
- Hãy phản chiếu toàn màn hình. Nút truyền bên trong video khiến TV tự tải video và đi ngoài VPN.
- Samsung khuyên tắt VPN nếu việc phản chiếu báo lỗi cài đặt VPN. Trong trường hợp đó hãy dùng cáp. Một số dịch vụ trả phí không cho phép phản chiếu.

Điểm phát sóng của điện thoại không giúp được: ứng dụng điện thoại của chúng tôi chia sẻ VPN qua địa chỉ và cổng, còn các TV này không có chỗ để nhập.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
