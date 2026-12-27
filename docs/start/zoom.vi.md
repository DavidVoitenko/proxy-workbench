---
layout: guide
lang: vi
title: "Zoom và họp video"
description: "Khắc phục cuộc gọi Zoom bị đứng hoặc không vào được, và chọn máy chủ phù hợp cho họp video."
entrance: open
order: 32
---

# Zoom và họp video

[English](zoom.md)

Cuộc họp Zoom bị đứng hình, mất tiếng hoặc không kết nối được trên mạng của bạn.

## Cách xử lý

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. [Hướng dẫn mạng của Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) khuyên bỏ qua proxy web cho âm thanh và video thời gian thực vì proxy làm tăng độ trễ. Nếu bạn đồng ý để Zoom thấy địa chỉ IP của mình, bạn có thể loại trừ Zoom bằng [Một chương trình qua VPN](one-program.vi.md).
2. Nếu mạng của bạn chặn Zoom, mở Proxy Workbench, chọn **Internet**, nhấn **Connect** (Kết nối) và bật **Entire computer** (Toàn bộ máy tính) ([Chọn những gì đi qua VPN](whole-computer.vi.md)) để luồng media UDP của Zoom (cổng 3478, 3479 và 8801 đến 8810 theo [Hỗ trợ Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)) đi qua VPN.
3. Chọn quốc gia gần bạn trong mục **Country** (Quốc gia) ([Chọn quốc gia](choose-country.vi.md)).
4. Nhấn **Speed and cleanliness** (Tốc độ và độ sạch) trước cuộc họp để kiểm tra tốc độ và độ ổn định ([Kiểm tra tốc độ và địa chỉ](check-connection.vi.md)).
5. Tham gia nhanh một cuộc gọi thử để kiểm tra micro và camera.

## Trên điện thoại Android

1. Mở [Workbench VPN](phone-android.vi.md), chạm **Dùng cho: mọi việc**, rồi chọn **Cuộc gọi**.
2. Chạm **Kết nối**, sau đó kiểm tra độ trễ UDP trong **Thêm** → **Trò chơi và cuộc gọi** nếu âm thanh bị trễ.

Máy chủ công cộng miễn phí có thể chậm hoặc ngắt giữa cuộc gọi. Với cuộc gọi công việc hoặc cuộc họp dài, [máy chủ của riêng bạn](own-server.vi.md) ổn định hơn.

## Nếu không hoạt động

- Âm thanh hoặc hình ảnh bị giật. Chọn quốc gia gần hơn hoặc nhấn **Another server** (Máy chủ khác), và tắt video HD trong cuộc gọi.
- Zoom báo lỗi mạng. Kiểm tra xem **Entire computer** (Toàn bộ máy tính) đã bật chưa. Trên mạng công ty hoặc trường học, tường lửa nghiêm ngặt có thể chặn hoàn toàn UDP.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
