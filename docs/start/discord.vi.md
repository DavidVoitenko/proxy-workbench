---
layout: guide
lang: vi
title: "Discord: gọi thoại và chia sẻ màn hình"
description: "Sửa lỗi gọi thoại Discord qua VPN có hỗ trợ UDP và chỉ cho Discord đi qua VPN."
entrance: open
order: 33
---

# Discord: gọi thoại và chia sẻ màn hình

[English](discord.md)

Trò chuyện Discord không mở được, gọi thoại bị kẹt ở RTC Connecting hoặc No Route, hoặc không chia sẻ được màn hình.

[Hướng dẫn lỗi kết nối thoại của Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) cho biết gọi thoại Discord cần UDP và chỉ hoạt động trên VPN hỗ trợ UDP. Proxy chỉ dành cho trình duyệt sẽ không truyền lưu lượng thoại của Discord.

## Chỉ Discord đi qua VPN (Windows và Linux)

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet**. Nhấn **All ways and settings** (Tất cả cách và cài đặt), sau đó **Choose which sites go through the connection** (Chọn trang web đi qua kết nối).
2. Chỉ tiếp tục nếu bạn đồng ý cho các chương trình khác dùng địa chỉ thật của mình. Dưới mục **Programs** (Chương trình), chọn **Only these programs through the VPN** (Chỉ các chương trình này đi qua VPN), nhấn **Choose a program** (Chọn chương trình), rồi chọn Discord (nếu bản cập nhật đặt nó trong thư mục phiên bản, hãy chọn tệp chạy Discord bên trong thư mục đó).
3. Bật **Whole computer, every program (VPN)** (Toàn bộ máy tính, mọi chương trình (VPN)) để ứng dụng có thể phân luồng theo từng chương trình và truyền UDP.
4. Nhấn **Save** (Lưu), rồi nhấn **Connect** (Kết nối) ([Chọn thứ gì đi qua VPN](whole-computer.vi.md)).

Nếu máy Mac của bạn không có mục chọn chương trình, hãy bật **Entire computer** (Toàn bộ máy tính) cho cuộc gọi thoại, hoặc dùng **Only sites from my list** (Chỉ trang web trong danh sách của tôi) cho chat trên web.

## Trên điện thoại Android

1. Mở [Workbench VPN](phone-android.vi.md), chạm **Dùng cho: mọi việc**, rồi chọn **Cuộc gọi** (hoặc mở **Thêm** → **Trò chơi và cuộc gọi**).
2. Chạm **Kết nối**. Nếu bạn đồng ý cho các ứng dụng khác thấy địa chỉ của mình, hãy tắt các ứng dụng khác trong mục **Thêm** → **Ứng dụng nào dùng VPN**.
3. Quay lại và chạm **Kết nối lại** nếu được nhắc. Nếu Android chặn kết nối khi không có VPN, các ứng dụng khác sẽ không có internet.

Máy chủ miễn phí thường chặn UDP hoặc ngắt giữa cuộc gọi; nếu cần gọi thoại lâu và chia sẻ màn hình, [máy chủ của riêng bạn](own-server.vi.md) sẽ ổn định hơn. Đừng nhập mật khẩu Discord trên máy chủ công khai miễn phí ([Có an toàn không?](is-it-safe.vi.md)).

## Nếu không hoạt động

- Cuộc gọi thoại vẫn kẹt ở RTC Connecting hoặc No Route. Đảm bảo đã bật **Entire computer** (Toàn bộ máy tính), sau đó nhấn **Another server** (Máy chủ khác) để tìm máy chủ truyền được UDP.
- Discord ngừng hoạt động sau khi cập nhật. Bản cập nhật có thể đổi vị trí tệp chương trình. Hãy xóa dòng cũ rồi chọn lại tệp Discord mới.
- Cuộc gọi thoại chỉ hoạt động trên trình duyệt. Hãy kiểm tra quy tắc tường lửa hoặc phần mềm diệt virus trên máy đối với Discord theo gợi ý trong [Hỗ trợ Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
