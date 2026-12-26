---
layout: guide
lang: vi
title: "Dịch vụ video và phát trực tuyến"
description: "Chọn máy chủ nhanh cho video, kiểm tra xem máy chủ mở được trang nào và hiểu vì sao ứng dụng phát trực tuyến chặn VPN."
entrance: open
order: 29
---

# Dịch vụ video và phát trực tuyến

[English](video-services.md)

Trang web video hoặc ứng dụng phát trực tuyến tải chậm, báo nội dung không khả dụng hoặc yêu cầu bạn tắt VPN hay proxy.

Các nền tảng phát trực tuyến lớn chủ động chặn địa chỉ VPN và trung tâm dữ liệu đã biết do vấn đề bản quyền theo khu vực. Chẳng hạn, [Trợ giúp Netflix](https://help.netflix.com/en/node/277) giải thích vì sao VPN và proxy gây lỗi proxy, và lưu ý rằng VPN không được hỗ trợ trên gói có quảng cáo hoặc sự kiện trực tiếp. Không VPN nào đảm bảo truy cập được mọi kho video.

## Trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **Country** (Quốc gia) và chọn quốc gia bạn cần ([Chọn quốc gia](choose-country.vi.md)).
3. Mở **All ways and settings** (Tất cả cách và cài đặt) → **Set which sites must open** (Đặt các trang web phải mở) → **Which sites must open?** (Những trang web nào phải mở?), nhập địa chỉ trang web (ví dụ `youtube.com`), nhấn **Save** (Lưu) rồi nhấn **Connect** (Kết nối).
4. Nhấn **Speed and cleanliness** (Tốc độ và độ sạch) để kiểm tra tốc độ và xem địa chỉ máy chủ có bị đánh dấu là proxy hay không ([Kiểm tra tốc độ và địa chỉ](check-connection.vi.md)).
5. Nếu bạn dùng ứng dụng xem video trên máy tính thay vì trình duyệt, hãy bật **Entire computer** (Toàn bộ máy tính) ([Chọn những gì đi qua VPN](whole-computer.vi.md)).

## Trên điện thoại Android

1. Mở [Workbench VPN](phone-android.vi.md), chạm **Dùng cho: mọi việc**, rồi chọn **Video** để ứng dụng ưu tiên các máy chủ nhanh và ổn định hơn.
2. Chọn quốc gia trong mục **Quốc gia** nếu cần rồi chạm **Kết nối**. Kiểm tra **Thêm** → **Trang web nào mở được** để thử các trang web phổ biến.

## Nếu không hoạt động

- Dịch vụ báo bạn đang dùng VPN hoặc proxy. Máy chủ công cộng miễn phí thường dễ bị nhận ra. Hãy thử **Another server** (Máy chủ khác), dùng [proxy riêng của bạn](own-proxy.vi.md), hoặc chỉ dùng **Everything except** (Tất cả ngoại trừ) nếu bạn đồng ý chia sẻ địa chỉ IP của mình với trang web đó và các tên miền phụ của nó.
- Video cứ bị đứng để tải. Trên máy tính, hãy [kiểm tra kết nối video](../vpn/network-modes.md) qua máy chủ hiện tại. Cách này đo tốc độ và khoảng dừng, nhưng không kiểm tra được quyền xem một bộ phim cụ thể.
- Xem trên TV hoặc máy chơi game. Xem [TV, máy chơi game hoặc bộ định tuyến](tv-console-router.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
