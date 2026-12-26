---
layout: guide
lang: vi
title: "Tin nhắn và cuộc gọi WhatsApp"
description: "Khắc phục cuộc gọi WhatsApp qua VPN bằng UDP, hoặc chạy WhatsApp Chat Proxy chính thức cho tin nhắn."
entrance: open
order: 30
---

# Tin nhắn và cuộc gọi WhatsApp

[English](whatsapp.md)

Tin nhắn WhatsApp không gửi được, hoặc cuộc gọi thoại và video cứ báo đang kết nối lại rồi ngắt.

## Cuộc gọi và tin nhắn trên điện thoại Android

1. Mở [Workbench VPN](phone-android.vi.md), chạm **Dùng cho: mọi việc**, rồi chọn **Cuộc gọi** để ứng dụng chọn các máy chủ cho phép UDP đi qua với độ trễ thấp và đều.
2. Chạm **Kết nối** và đảm bảo ứng dụng kết nối qua một máy chủ, không phải **Không dùng máy chủ**.
3. Nếu cuộc gọi vẫn bị giật, mở **Thêm** → **Trò chơi và cuộc gọi** rồi chạm **Tìm máy chủ cho trò chơi** để so sánh thời gian phản hồi UDP.

## Cuộc gọi và tin nhắn trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench, chọn **Internet**, nhấn **Connect** (Kết nối) và bật **Entire computer** (Toàn bộ máy tính) ([Chọn những gì đi qua VPN](whole-computer.vi.md)).
2. Cuộc gọi WhatsApp cần các cổng UDP và TCP 3478, 3480 và 3484 ([Hỏi đáp gọi điện WhatsApp](https://faq.whatsapp.com/1318057905455179)). Proxy chỉ dành cho trình duyệt không chuyển được cuộc gọi.

## Proxy cho tin nhắn không cần VPN trên điện thoại

1. Trên máy tính Linux có Docker, dùng lệnh `proxy-workbench whatsapp-proxy`. Xem kế hoạch (`plan`), kiểm tra ảnh Docker, rồi khởi động proxy (`start`) và lấy hướng dẫn cài đặt (`guide`) ([Hướng dẫn proxy WhatsApp](../gateway/whatsapp-proxy.md)).
2. Hãy dùng mạng đáng tin cậy. Ai truy cập được các cổng đang mở đều dùng được proxy đó. Trên điện thoại, mở **WhatsApp → Cài đặt → Bộ nhớ và dữ liệu → Proxy** rồi nhập địa chỉ ([Hỏi đáp proxy WhatsApp](https://faq.whatsapp.com/520504143274092)).

Proxy trò chuyện tích hợp của WhatsApp chỉ chuyển văn bản và tệp đa phương tiện, không chuyển cuộc gọi thoại hay video. Tin nhắn vẫn được WhatsApp mã hóa đầu cuối.

## Nếu không hoạt động

- Cuộc gọi cứ kết nối lại. Một số máy chủ miễn phí chặn hoặc làm rớt UDP. Nhấn **Another server** (Máy chủ khác) hoặc chọn quốc gia gần hơn. Nếu gọi thường xuyên, [máy chủ của riêng bạn](own-server.vi.md) ổn định hơn.
- WhatsApp Web hoạt động, còn ứng dụng máy tính thì không. Đảm bảo đã bật **Entire computer** (Toàn bộ máy tính).
- Tin nhắn dừng sau khi tắt proxy Docker. Hãy tắt cài đặt proxy trong WhatsApp.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
