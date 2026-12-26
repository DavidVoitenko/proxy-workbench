---
layout: guide
lang: vi
title: "Tắt VPN cho một ứng dụng trên iPhone"
description: "Vì sao iOS thường không cho phép loại trừ một ứng dụng khỏi VPN và những cách thực tế bạn có thể dùng trên iPhone."
entrance: open
order: 14.4
---

# Tắt VPN cho một ứng dụng trên iPhone

[English](iphone-exclude-app.md)

iOS thường không cho phép ứng dụng VPN thông thường loại trừ một ứng dụng khác theo tên. Apple giới hạn quy tắc VPN theo từng ứng dụng (Per-App VPN) cho các thiết bị do tổ chức quản lý qua MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Vì vậy cả [Hiddify](https://apps.apple.com/app/id6596777532) lẫn [Karing](https://apps.apple.com/app/id6472431552) đều không có danh sách loại trừ ứng dụng như trên Android.

## Nên dùng cách nào thay thế

### 1. Quy tắc theo tên trang web (tên miền)

Nếu một dịch vụ từ chối VPN, hãy thêm tên miền của dịch vụ đó (ví dụ tên miền của ngân hàng) vào quy tắc kết nối trực tiếp trong [Karing](https://apps.apple.com/app/id6472431552) hoặc [Streisand](https://apps.apple.com/app/id6450534064). Các yêu cầu tới tên miền đó sẽ đi trực tiếp, còn lưu lượng khác vẫn đi qua VPN.

### 2. Tắt VPN khi ứng dụng đó đang mở

Với ứng dụng **Phím tắt** của Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) và **Karing**, tạo hai tự động hóa:

1. **Tự động hóa → + → Ứng dụng**: chọn ứng dụng, chọn **Được mở**, chọn **Chạy ngay lập tức** và thêm tác vụ **Karing** để tắt VPN.
2. Tạo tự động hóa thứ hai với **Được đóng** để bật lại **Karing**.

Xem các bước đầy đủ tại [Tự động bật VPN trên iPhone](iphone-auto-vpn.vi.md). Lưu ý rằng khi ứng dụng đó đang mở, toàn bộ lưu lượng trên iPhone sẽ đi trực tiếp không qua VPN.

### 3. Quy tắc khu vực bên trong ứng dụng

Chọn quốc gia hiện tại của bạn khi thiết lập: **Region** trong [Hiddify](https://apps.apple.com/app/id6596777532) hoặc **Quốc gia hoặc Khu vực** (Country Or Region) trong [Karing](https://apps.apple.com/app/id6472431552). Cách này tự động cho nhiều trang web nội địa đi trực tiếp mà bạn không cần tự tạo danh sách.

### 4. Qua máy tính tại nhà

Khi iPhone kết nối qua Proxy Workbench bằng cách **Without apps, over this Wi-Fi** (Không cần ứng dụng, qua Wi-Fi này) ([hướng dẫn](phone-iphone.vi.md#2-không-cần-ứng-dụng-qua-wi-fi-này)), trên máy tính (chương trình hiển thị bằng tiếng Anh) hãy mở **All ways and settings** (Tất cả cách và cài đặt) → **Choose which sites go through the connection** (Chọn trang web đi qua kết nối) → **All except** (Tất cả trừ), thêm các tên miền rồi nhấn **Save** (Lưu).

Trên Android và máy tính để bàn, bạn có thể loại trừ từng ứng dụng theo tên trực tiếp ([Một chương trình qua VPN](one-program.vi.md)).

## Cần lưu ý

Mọi trang web hoặc ứng dụng đi trực tiếp sẽ thấy địa chỉ IP thật của bạn, và nhà mạng cũng thấy bạn mở trang đó. Với ngân hàng, mật khẩu và thanh toán, đi trực tiếp thường an toàn hơn dùng máy chủ miễn phí do người lạ vận hành.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
