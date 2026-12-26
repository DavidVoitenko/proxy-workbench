---
layout: guide
lang: vi
title: "VPN miễn phí qua proxy miễn phí"
description: "Ứng dụng tìm proxy miễn phí, kiểm tra chúng trên trang web của bạn rồi kết nối qua một proxy hoạt động."
entrance: open
order: 11
---

# VPN miễn phí qua proxy miễn phí

[English](free-proxies-vpn.md)

Nút **Connect** (Kết nối) vốn đã thử proxy miễn phí khi không tìm thấy cách nào tốt hơn. Hãy dùng trang này khi bạn muốn dùng đúng loại proxy đó, chẳng hạn cho một trang web cụ thể.

**Nút cần chọn: Find and connect (Tìm và kết nối)**

## Cách làm

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt), sau đó chọn **Free ways: without a server, Telegram** (Cách miễn phí: không cần máy chủ, Telegram).
3. Mở **Free proxies found and checked by the app** (Proxy miễn phí do ứng dụng tìm và kiểm tra).
4. Nhập trang web bạn cần hoặc để trống ô này.
5. Đánh dấu **I understand the risk and will not enter passwords** (Tôi hiểu rủi ro và sẽ không nhập mật khẩu) rồi nhấn **Find and connect** (Tìm và kết nối). Ứng dụng sẽ đọc các danh sách mở và đếm: **Checking which ones work** (Đang kiểm tra proxy nào hoạt động).
6. Khi thấy **You are connected** (Đã kết nối), hãy mở trang web.

<img src="../assets/screenshots/open/free-proxies.webp" alt="Ứng dụng đang đếm các proxy miễn phí đã được kiểm tra" width="440">

## Ứng dụng kiểm tra những gì

- Trang web bạn nhập có thực sự mở được qua proxy hay không.
- Không ai tráo chứng chỉ của trang web đó vào lúc kiểm tra. Proxy bị phát hiện làm vậy sẽ bị loại.
- Proxy vẫn đang hoạt động. Khi proxy ngừng chạy, ứng dụng sẽ chuyển sang proxy tiếp theo và báo cho bạn khi sắp hết proxy.

## Chủ sở hữu proxy nhìn thấy gì

Người lạ vận hành các proxy này. Chủ sở hữu thấy địa chỉ của bạn và bạn mở những trang web nào. Nội dung bạn đọc và nhập trên trang web có `https://` vẫn được giữ kín với họ. Nhà mạng của bạn vẫn thấy bạn mở những trang web nào.

**Khi nào không nên dùng:** cho ngân hàng, thư điện tử, công việc và mọi thứ có mật khẩu. Với những việc đó, hãy dùng [proxy riêng của bạn](own-proxy.vi.md).

## Nếu không hoạt động

- **Không tìm thấy proxy nào.** Để trống ô trang web rồi nhấn lại nút.
- **Chậm.** Đó là điều bình thường với proxy miễn phí. Nhấn **Find more free proxies** (Tìm thêm proxy miễn phí).
- **Lúc đầu chạy rồi ngừng.** Proxy miễn phí chỉ sống vài giờ, không phải vài tháng. Hãy tìm lại.
- **Bạn cần chính các địa chỉ proxy.** Xem [Tìm proxy miễn phí hoạt động](find-free-proxies.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
