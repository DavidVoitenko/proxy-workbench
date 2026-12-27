---
layout: guide
lang: vi
title: "Nintendo Switch và Switch 2 qua VPN"
description: "Nhập địa chỉ và cổng từ điện thoại Android hoặc máy tính vào cài đặt mạng của Switch."
entrance: open
order: 18
---

# Nintendo Switch và Switch 2 qua VPN

[English](nintendo-switch.md)

Bạn không thể cài ứng dụng VPN lên Nintendo Switch hoặc Switch 2, nhưng cài đặt mạng có mục proxy thủ công. Proxy là địa chỉ của điện thoại hoặc máy tính giúp chuyển lưu lượng web của máy chơi game qua VPN.

**Bạn cần có:** Nintendo Switch hoặc Switch 2, và điện thoại Android hoặc máy tính trong cùng Wi-Fi tại nhà hoặc điểm phát sóng của điện thoại (hoặc nối dây với cùng bộ định tuyến). Wi-Fi khách tách biệt các thiết bị nên sẽ không dùng được.

**Nút cần dùng: Chia sẻ VPN** (Android)

## Từ điện thoại Android

1. Kết nối **Workbench VPN** trên điện thoại qua một máy chủ. Chế độ vượt chặn trực tiếp không chia sẻ được. Cách cài ứng dụng: [Android](phone-android.vi.md).
2. Trên trang chính, chạm **Chia sẻ VPN cho TV** (hoặc mở **Thêm → Chia sẻ VPN**) rồi chạm **Bật chia sẻ**. Giữ nguyên trang này mở: **Địa chỉ** và **Cổng** nằm ngay bên dưới các bước (cổng thường là `8899`).
3. Kết nối Switch hoặc Switch 2 vào cùng mạng Wi-Fi, điểm phát sóng của điện thoại hoặc bằng cáp LAN vào cùng bộ định tuyến.
4. Mở cài đặt proxy ([hướng dẫn của Nintendo](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): HOME Menu → System Settings → Internet → Internet Settings. Với Wi-Fi, chọn mạng của bạn dưới mục Registered Networks; trên Switch 2 cắm LAN qua dock, chọn Wired Connection dưới mục Saved Networks. Chọn Change Settings → Proxy Settings → On.
5. Nhập địa chỉ điện thoại vào ô Server và số cổng vào ô Port. Giữ Auto-Authentication ở trạng thái Off (để trống tên đăng nhập và mật khẩu). Chọn Save, rồi chọn **OK**.
6. Kết nối mạng hoặc chạy Test Connection. Điện thoại sẽ hỏi đó có phải thiết bị của bạn không: chạm **Cho phép**. Chạy lại Test Connection trên máy chơi game.

**Cách nhận biết đã hoạt động:** Test Connection thành công, địa chỉ máy chơi game xuất hiện dưới mục **Thiết bị được phép** trên điện thoại, và Nintendo eShop hoặc video mở ra ở quốc gia của VPN.

## Từ máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench trên máy tính rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download). Nhấn **Connect** (Kết nối).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt) → **Connect a phone, a TV, a console or a router** (Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến), rồi chọn **TV and console** (TV và máy chơi game), **Console, or a TV with a proxy setting** (Máy chơi game, hoặc TV có cài đặt proxy) và **Show the address and the port** (Hiển thị địa chỉ và cổng). **Address** (Địa chỉ) và **Port** (Cổng) sẽ hiện trên trang đó (thường là cổng `8888`, `8080` hoặc `3128`). Trên Wi-Fi công cộng không có mật khẩu, ứng dụng sẽ hỏi trước vì người lạ cùng dùng mạng đó.
3. Nhập địa chỉ và cổng đó trên Switch hoặc Switch 2 tại mục Proxy Settings, giữ Auto-Authentication là Off, rồi chọn Save và **OK**.
4. Chạy Test Connection trên máy chơi game. Nhấn **Yes, allow** (Cho phép) trên máy tính, sau đó chạy lại Test Connection.

**Cách nhận biết đã hoạt động:** máy tính hiển thị **It works through this computer.** (Đang hoạt động qua máy tính này.) bên cạnh địa chỉ máy chơi game, và Test Connection thành công.

## Những gì đi qua VPN và cách tắt lại

- Nintendo eShop, cập nhật, tải xuống và video đi qua VPN (chỉ TCP).
- Chơi trực tuyến chủ yếu dùng UDP nên đi vòng qua proxy. Để chơi trực tuyến, bạn cần bộ định tuyến có [máy chủ riêng](i-have-a-key.vi.md). Xem [TV, máy chơi game hoặc bộ định tuyến](tv-console-router.vi.md).
- Trên điện thoại Android, quyền cho phép chỉ có hiệu lực trong phiên này. Nếu VPN hoặc Wi-Fi bị ngắt, việc chia sẻ sẽ tự dừng. Chạm **Ngắt kết nối** cạnh thiết bị hoặc **Tắt chia sẻ** để kết thúc.
- Trên máy tính, quyền truy cập được lưu lại trên cùng mạng tại nhà sau khi khởi động lại (tối đa 8 thiết bị cùng lúc). Dùng **Remove** (Xóa) cạnh thiết bị hoặc **Turn off for all** (Tắt cho tất cả) để kết thúc.
- Khi ngừng chia sẻ hoặc máy tính tắt, máy chơi game sẽ không có internet. Đặt Proxy Settings về lại Off rồi chọn Save.

## Nếu không hoạt động

- **Điện thoại hoặc máy tính không hỏi.** Máy chơi game phải ở trong cùng mạng tại nhà, không phải Wi-Fi khách. Cho phép kết nối đến nếu tường lửa trên máy tính hỏi.
- **Trước đó dùng được rồi ngừng.** Bộ định tuyến có thể đã cấp địa chỉ mới cho điện thoại hoặc máy tính, hoặc điện thoại đã ngừng chia sẻ. Kiểm tra lại màn hình rồi nhập địa chỉ và cổng hiện tại.
- **eShop mở được nhưng không chơi trực tuyến được.** Lưu lượng trò chơi qua UDP đi vòng qua proxy. Chơi trực tuyến cần bộ định tuyến có máy chủ riêng.
- **Không có internet sau khi tắt chia sẻ.** Đặt Proxy Settings về lại Off trên Switch hoặc Switch 2 rồi lưu lại.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
