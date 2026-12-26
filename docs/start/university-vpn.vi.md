---
layout: guide
lang: vi
title: "Dùng VPN trường đại học cùng Proxy Workbench"
description: "Giữ VPN của trường bật cho các trang học tập trong khi Proxy Workbench mở các trang khác trên trình duyệt."
entrance: open
order: 38
---

# Dùng VPN trường đại học cùng Proxy Workbench

[English](university-vpn.md)

Bạn cần giữ VPN của trường đại học bật cho cổng thông tin nội bộ và tạp chí thư viện, đồng thời mở các trang web khác qua Proxy Workbench mà hai VPN không làm hỏng nhau.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Hãy kiểm tra quy định mạng của trường trước ([Tôi có thể dùng Proxy Workbench ở nơi làm việc không?](use-at-work.vi.md)). Kết nối VPN của trường như bình thường.
2. Mở Proxy Workbench rồi vào **Internet → All ways and settings → Choose which sites go through the connection** (Internet → Tất cả cách và cài đặt → Chọn trang web đi qua kết nối).
3. Chọn **Browser and most programs** (Trình duyệt và hầu hết chương trình) và giữ **Entire computer** (Toàn bộ máy tính) ở trạng thái tắt. Như vậy Proxy Workbench sẽ dùng proxy hệ thống và không đụng tới đường hầm VPN của trường.
4. Chọn **Everything except** (Tất cả ngoại trừ), nhập các tên miền của trường mỗi dòng một tên miền (cổng thông tin, email, thư viện) rồi nhấn **Save** (Lưu). Các trang đó sẽ đi thẳng qua VPN của trường.
5. Quay lại **Internet** rồi nhấn **Connect** (Kết nối). Nếu bạn đã thử **Entire computer** (Toàn bộ máy tính) và gặp xung đột, hãy nhấn **Connect the browser only** (Chỉ kết nối trình duyệt). Nếu thấy thông báo cảnh báo về một VPN khác, hãy nhấn **Name the work sites** (Chỉ định các trang công việc) để xem lại danh sách.

Hãy giữ **Always hide my address** (Luôn ẩn địa chỉ của tôi) ở trạng thái tắt khi dùng ngoại lệ trang web: khi bật mục đó, các ngoại lệ sẽ bị bỏ qua.

Không bao giờ gửi tài khoản trường học, bài thi hoặc tài nguyên nội bộ qua máy chủ miễn phí của người lạ ([Có an toàn không?](is-it-safe.vi.md)). Trên Windows và Linux, bạn cũng có thể loại trừ một ứng dụng máy tính trong mục **Programs without the VPN** (Chương trình không dùng VPN) ([Một chương trình qua VPN](one-program.vi.md)); trên macOS, hãy dùng danh sách trang web ở trên.

## Nếu không hoạt động

- **Cổng thông tin của trường yêu cầu đăng nhập lại hoặc từ chối địa chỉ.** Thêm tất cả tên miền phụ của trường vào **Everything except** (Tất cả ngoại trừ), lưu lại rồi tải lại trang.
- **VPN của trường chặn thay đổi proxy cục bộ.** Hãy hỏi bộ phận hỗ trợ CNTT của trường. Không tìm cách ghi đè chính sách mạng được quản lý.
- **Vẫn bị xung đột.** Làm theo [Giữ VPN khác bật khi duyệt web](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) hoặc xem [Đã kết nối, nhưng không mở được gì](connected-but-nothing-opens.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
