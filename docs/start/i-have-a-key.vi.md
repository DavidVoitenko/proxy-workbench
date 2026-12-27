---
layout: guide
lang: vi
title: "Kết nối máy chủ riêng của bạn"
description: "Dán liên kết máy chủ riêng như VLESS, Shadowsocks, Trojan và các loại khác để kết nối."
entrance: expert
order: 30
---

# Kết nối máy chủ riêng của bạn

[English](i-have-a-key.md)

Bạn không cần bước này để bắt đầu: [một nút bấm](connect.vi.md) tự tìm máy chủ miễn phí. Bạn đã mua VPN? Hãy dùng ứng dụng của dịch vụ VPN đó. Trang này dành cho người tự vận hành máy chủ.

Máy chủ cấp cho bạn một liên kết bắt đầu bằng `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` hoặc `wireguard://`. Liên kết bắt đầu bằng `https://` có thể chứa nhiều máy chủ cùng lúc. Chưa có máy chủ? [Ứng dụng sẽ tự thiết lập một máy chủ](own-server.vi.md).

**Nút cần chọn: Check and connect (Kiểm tra và kết nối)**

## Cách làm

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Sao chép toàn bộ dòng, từ ký tự đầu tiên đến ký tự cuối cùng.
2. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Nhấn **I have my own proxy** (Tôi có proxy riêng) rồi dán dòng đó vào. Ô này nhận cả liên kết máy chủ và ứng dụng sẽ báo nó nhận diện được gì.
4. Nhấn **Check and connect** (Kiểm tra và kết nối).
5. Khi thấy **You are connected** (Đã kết nối), hãy mở trang web trước đó không mở được.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Ô đã dán liên kết và nút Check and connect" width="440">

**Điều cần biết.** Công ty lưu trữ (hosting) máy chủ của bạn thấy lưu lượng đi tới đâu. Liên kết mở quyền dùng máy chủ của bạn: hãy giữ kín cho riêng mình.

## Nhiều máy chủ

- Dán bao nhiêu máy chủ tùy ý. Ứng dụng sẽ chọn máy chủ nhanh nhất và tự chuyển khi một máy chủ lỗi.
- Máy chủ riêng của bạn luôn được ưu tiên trước máy chủ miễn phí.
- Liên kết `https://` còn hiển thị dung lượng còn lại và thời hạn sử dụng nếu máy chủ có gửi thông tin đó.
- Muốn chuyển sang điện thoại? Xem [Android](phone-android.vi.md) và [iPhone](phone-iphone.vi.md).

## Nếu không hoạt động

- **Ứng dụng không nhận ra dòng đó.** Đã bị thiếu một phần. Hãy sao chép lại.
- **Đó là một tệp hoặc hình ảnh có mã vuông.** Trên điện thoại Android, chạm **Thêm**, sau đó chọn **Proxy của tôi** rồi **Quét mã QR**. Trên máy tính, dán liên kết dưới dạng văn bản. Tệp có đuôi `.pwopen` cũng mở ở cùng nơi: trên điện thoại chạm **Mở tệp**, trên máy tính nhấn **What else fits** (Còn cách nào phù hợp), rồi chọn **Open the file** (Mở tệp).
- **Không máy chủ nào phản hồi.** Máy chủ đang tắt hoặc bị chặn ở chỗ bạn. Kiểm tra trong bảng điều khiển của nhà cung cấp hosting, hoặc [thiết lập lại](own-server.vi.md).
- **Máy chủ từ chối bạn.** Liên kết đã hết hạn. Lấy liên kết mới từ máy chủ.
- **Bạn có proxy kèm tên đăng nhập và mật khẩu.** Xem [Proxy riêng của tôi](own-proxy.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
