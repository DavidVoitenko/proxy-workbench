---
layout: guide
lang: vi
title: "PlayStation: dùng PS5 và PS4 qua VPN"
description: "Nhập địa chỉ và cổng từ điện thoại Android hoặc máy tính vào cài đặt mạng PlayStation."
entrance: open
order: 17
---

# PlayStation: dùng PS5 và PS4 qua VPN

[English](playstation.md)

Bạn không thể cài ứng dụng VPN lên PlayStation, nhưng có thể cài proxy ([hướng dẫn của Sony](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation không hỗ trợ mạng chỉ có IPv6.

**Bạn cần gì:** PS5 hoặc PS4 cùng điện thoại Android hoặc máy tính trong cùng mạng gia đình (không dùng Wi-Fi khách).

**Nút cần dùng: Chia sẻ VPN** (Android)

## Từ điện thoại Android

1. Kết nối **Workbench VPN** trên điện thoại qua một máy chủ (chế độ bỏ qua trực tiếp không thể chia sẻ; [hướng dẫn cài đặt](phone-android.vi.md)).
2. Mở **Thêm → Chia sẻ VPN** rồi chạm **Bật chia sẻ**. **Địa chỉ** và **Cổng** sẽ hiện ra (thường là `8899`).
3. Kết nối PlayStation vào cùng Wi-Fi, điểm phát sóng của điện thoại hoặc cắm cáp LAN vào bộ định tuyến gia đình.
4. Mở các ô nhập proxy (menu trên PlayStation hiển thị bằng tiếng Anh):
   - PS5: Settings → Network → Settings → Set Up Internet Connection. Chọn mạng của bạn, nhấn Options trên tay cầm, chọn Advanced Settings, rồi Proxy Server.
   - PS4: Settings → Network → Set Up Internet Connection → Custom (để IP, DHCP, DNS và MTU ở Automatic cho đến khi Proxy Server hiện ra).
5. Đặt Proxy Server thành Use rồi điền đúng hai ô: Address (từ **Địa chỉ** trên điện thoại hoặc máy tính) và Port Number (từ **Cổng**). Không có ô đăng nhập. Chọn Done.
6. Chạy Test Internet Connection. Chạm **Cho phép** trên điện thoại, rồi chạy lại bài kiểm tra trên PlayStation.

**Cách nhận biết đang hoạt động:** bài kiểm tra thành công, máy chơi game hiện dưới mục **Thiết bị được phép** và cửa hàng mở theo quốc gia của VPN.

## Từ máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench trên máy tính rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download). Nhấn **Connect** (Kết nối).
2. Nhấn **All ways and settings → Connect a phone, a TV, a console or a router** (Tất cả cách và cài đặt → Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến), rồi chọn **TV and console** (TV và máy chơi game), **Console, or a TV with a proxy setting** (Máy chơi game, hoặc TV có cài đặt proxy) và **Show the address and the port** (Hiện địa chỉ và cổng). **Address** (Địa chỉ) và **Port** (Cổng) sẽ hiện trên trang đó (thường là cổng `8888`, `8080` hoặc `3128`). Trên Wi-Fi công cộng không có mật khẩu, ứng dụng sẽ hỏi trước vì người lạ dùng chung mạng đó.
3. Nhập địa chỉ và cổng đó trên PS5 hoặc PS4 trong cùng menu Proxy Server rồi chọn Use.
4. Chạy Test Internet Connection trên PlayStation. Nhấn **Yes, allow** (Cho phép) trên máy tính, rồi chạy lại Test Internet Connection trên máy chơi game.

**Cách nhận biết đang hoạt động:** máy tính hiện **It works through this computer.** (Đang hoạt động qua máy tính này.) bên cạnh địa chỉ máy chơi game và bài kiểm tra trên PlayStation thành công.

## Dữ liệu nào đi qua VPN và cách chuyển lại

- PlayStation Store, ứng dụng xem video và tải game đi qua VPN (chỉ TCP).
- Chơi trực tuyến chủ yếu dùng UDP và đi ngoài proxy. Để chơi trực tuyến bạn cần [máy chủ riêng của bạn](i-have-a-key.vi.md) trên bộ định tuyến, hoặc [VPN cho cả nhà](home-gateway.vi.md) trên máy tính Linux cắm cáp mạng có máy chủ riêng (máy chủ miễn phí hợp với cửa hàng, video và tải xuống, không hợp để chơi trực tuyến với bạn bè). Xem [TV, máy chơi game hoặc bộ định tuyến](tv-console-router.vi.md).
- Trên điện thoại Android, quyền cho phép chỉ có hiệu lực trong phiên này. Nếu mất VPN hoặc Wi-Fi, tính năng chia sẻ sẽ tự tắt. Chạm **Ngắt kết nối** bên cạnh thiết bị hoặc **Tắt chia sẻ** để dừng.
- Trên máy tính, quyền truy cập được lưu lại trên cùng mạng gia đình sau khi khởi động lại (tối đa 8 thiết bị cùng lúc). Dùng **Remove** (Xóa) bên cạnh thiết bị hoặc **Turn off for all** (Tắt cho tất cả) để dừng.
- Khi ngừng chia sẻ hoặc máy tính tắt, PlayStation sẽ mất Internet. Mở lại menu Proxy Server và đặt lại thành Do Not Use.

## Nếu không hoạt động

- **Điện thoại hoặc máy tính không hỏi gì.** Máy chơi game phải ở cùng mạng gia đình, không dùng Wi-Fi khách. Hãy cho phép kết nối đến nếu tường lửa máy tính hỏi.
- **Đang chạy tốt rồi dừng.** Có thể bộ định tuyến đã cấp địa chỉ mới cho điện thoại hoặc máy tính, hoặc chia sẻ trên điện thoại đã tắt. Kiểm tra lại màn hình rồi nhập địa chỉ và cổng hiện tại lên máy chơi game.
- **Cửa hàng mở được nhưng chơi trực tuyến không được.** Lưu lượng game qua UDP đi ngoài proxy. Chơi trực tuyến cần bộ định tuyến có máy chủ riêng.
- **Mất Internet sau khi tắt chia sẻ.** Đặt Proxy Server lại thành Do Not Use trên PlayStation.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
