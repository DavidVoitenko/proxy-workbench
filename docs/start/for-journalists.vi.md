---
layout: guide
lang: vi
title: "Lưu ý dành cho nhà báo"
description: "VPN bảo vệ được gì, không ẩn được gì và khi nào bạn nên dùng Tor Browser thay thế."
entrance: open
order: 4.3
---

# Lưu ý dành cho nhà báo

[English](for-journalists.md)

Bạn làm việc với nguồn tin nhạy cảm hoặc các trang web bị chặn và cần biết VPN bảo vệ được gì, để lộ gì và khi nào cần dùng Tor.

1. Hiểu giới hạn của mọi VPN. VPN chỉ chuyển niềm tin từ nhà mạng sang chủ máy chủ. Đừng bao giờ dùng máy chủ miễn phí của người lạ cho nguồn tin, bản nháp, tài khoản hay mật khẩu ([Có an toàn không?](is-it-safe.vi.md)). Nhà mạng vẫn có thể phát hiện bạn dùng VPN, và bất kỳ trang nào bạn đăng nhập vẫn biết tài khoản của bạn.
2. Dùng máy chủ riêng hoặc hai chặng cho công việc hằng ngày. Nên ưu tiên [máy chủ của riêng bạn](own-server.vi.md). Khi không muốn một máy chủ duy nhất vừa thấy địa chỉ của bạn vừa thấy trang bạn mở, hãy chọn bảo vệ **Hai lớp** hoặc **Kín** (trên máy tính chưa có tiếng Việt, các nút hiển thị là **Internet → All ways and settings → Protection: usual, sealed, double or Tor**; trên Android: **Thêm → Bảo vệ**; xem [Bảo vệ hai lớp](../vpn/double-protection.md)) và bật **Entire computer** (Toàn bộ máy tính) cùng công tắc ngắt mạng khi rớt VPN ([Chọn thứ gì đi qua VPN](whole-computer.vi.md)).
3. Dùng Tor Browser để bảo vệ danh tính hoặc nguồn tin. Trình duyệt thông thường vẫn để lộ cookie và dấu vân tay trình duyệt ngay cả khi qua VPN hoặc tuyến **Through Tor** (Qua Tor) của ứng dụng. Hãy tải [Tor Browser](https://www.torproject.org/download/) chính thức và đọc [Sách hướng dẫn Tor Browser](https://tb-manual.torproject.org/). Proxy Workbench cũng có thể dùng **Through Tor** kèm cầu nối khi các cách nhanh hơn thất bại ([Tor và WARP](../vpn/tor-and-warp.md)), dù mạng vẫn có thể nhận ra bạn dùng Tor.
4. Giảm dấu hiệu trên điện thoại khi biểu tượng VPN gây rủi ro. Trên Android, mở **Thêm → Ứng dụng kín đáo** để chọn biểu tượng và tên trung tính (**Máy tính**, **Ghi chú**, **Thời tiết** hoặc **Đồng hồ**), khóa ứng dụng hoặc **Xóa tất cả**. Android vẫn hiện tên thật trong cài đặt hệ thống và biểu tượng VPN trên thanh trạng thái khi đang kết nối.
5. Chia sẻ ứng dụng ngoại tuyến khi bị chặn tải xuống. Làm theo hướng dẫn cho Wi-Fi nội bộ hoặc tệp `.pwopen` đã mã hóa trên USB ([Chuyển ứng dụng khi không có Internet](without-internet.vi.md)).

## Nếu có sự cố xảy ra

Hãy ngừng gửi dữ liệu nhạy cảm. Tránh đăng thông tin nhạy cảm công khai lên GitHub vì bài đăng và dấu sao sẽ hiện cạnh tên tài khoản của bạn. Nếu bạn đã nhập thông tin đăng nhập trên máy chủ của người lạ hoặc thấy [cảnh báo chứng chỉ](certificate-error.vi.md), hãy làm theo các bước khắc phục trong [Có an toàn không?](is-it-safe.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
