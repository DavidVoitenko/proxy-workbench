---
layout: guide
lang: vi
title: "Nhắn tin, gọi điện Signal và TLS proxy"
description: "Kết nối tin nhắn và cuộc gọi Signal qua VPN, hoặc nhập liên kết TLS proxy của Signal."
entrance: open
order: 31
---

# Nhắn tin, gọi điện Signal và TLS proxy

[English](signal.md)

Signal không gửi được tin nhắn hoặc không kết nối được cuộc gọi thoại và video trên mạng của bạn.

## Cần làm gì

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Trước tiên, hãy thử tính năng vượt chặn có sẵn trong Signal (Cài đặt Signal → Quyền riêng tư → Nâng cao → Censorship circumvention) nếu thiết bị của bạn có mục này.
2. Trên máy tính, mở Proxy Workbench, chọn **Internet**, nhấn **Connect** (Kết nối) và bật **Entire computer** (Toàn bộ máy tính) ([Chọn dữ liệu đi qua VPN](whole-computer.vi.md)) để Signal Desktop và lưu lượng cuộc gọi UDP đều đi qua VPN.
3. Trên điện thoại, mở liên kết proxy Signal (`https://signal.tube/#...`) từ người bạn tin tưởng rồi xác nhận trong Signal ([Hỗ trợ proxy Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. Để tự chạy TLS proxy trên máy chủ riêng, hãy làm theo hướng dẫn chính thức [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy). Proxy Workbench không tự động thiết lập TLS proxy của Signal.

## Trên điện thoại Android

1. Mở [Workbench VPN](phone-android.vi.md), chạm **Dùng cho: mọi việc**, rồi chọn **Cuộc gọi**.
2. Chạm **Kết nối** rồi kiểm tra **Thêm** → **Trò chơi và cuộc gọi** nếu chất lượng giọng nói không ổn định.

Signal mã hóa đầu cuối cả tin nhắn và cuộc gọi, nên proxy hay máy chủ VPN không đọc được nội dung tin nhắn, dù proxy vẫn thấy địa chỉ IP của bạn. Cuộc gọi Signal cần TCP 443 và hoạt động tốt nhất khi mở UDP (bao gồm cổng 3478 và 10000 cho cuộc gọi nhóm) ([Hỗ trợ Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Nếu không hoạt động

- Nhắn tin được nhưng không gọi được. Máy chủ có thể chặn UDP. Nhấn **Another server** (Máy chủ khác) trên máy tính, hoặc dùng **Trò chơi và cuộc gọi** trên Android.
- Signal Desktop vẫn ngoại tuyến. Kiểm tra xem **Entire computer** (Toàn bộ máy tính) đã được bật chưa.
- Liên kết TLS proxy không kết nối được. Hãy hỏi lại người vận hành proxy đó, hoặc chuyển sang dùng VPN.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
