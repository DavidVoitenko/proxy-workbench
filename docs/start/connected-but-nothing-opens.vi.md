---
layout: guide
lang: vi
title: "Đã kết nối nhưng không mở được gì"
description: "Năm lý do, theo thứ tự kiểm tra, khi VPN báo đang bật nhưng các trang vẫn trống."
entrance: both
order: 1.5
---

# Đã kết nối nhưng không mở được gì

[English](connected-but-nothing-opens.md)

Ứng dụng báo đã kết nối nhưng các trang vẫn không tải được. Hãy xem lần lượt từ trên xuống và dừng ở lý do đầu tiên đúng với bạn.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

**Nút cần nhấn: Speed and cleanliness (Tốc độ và độ sạch)**

## 1. Bản thân mạng Internet

Nhấn **Disconnect** (Ngắt kết nối) rồi mở một trang web bất kỳ.

- Lúc này vẫn không mở được gì? Hãy kiểm tra Wi-Fi, dây cáp hoặc dung lượng gói cước của bạn.
- Mạng quán cà phê, khách sạn hoặc nhà ga có thể yêu cầu đăng nhập hoặc thanh toán trước. Làm bước đó trên trình duyệt, rồi nhấn **Connect** (Kết nối) lại.

## 2. Ngày và giờ

Nếu đồng hồ sai, các trang web và máy chủ sẽ không trả lời. Ứng dụng sẽ báo điều này và hiện nút **Open date and time** (Mở ngày và giờ). Chỉnh lại giờ rồi kết nối lại.

## 3. Máy chủ

Đọc dòng chữ lớn. Một máy chủ miễn phí có thể chạy lúc mới kết nối nhưng ngừng sau một phút.

- **Weak connection (Kết nối yếu):** chờ một phút, ứng dụng đang chọn máy chủ khác.
- **You are connected (Đã kết nối):** nhấn **Speed and cleanliness** (Tốc độ và độ sạch), sau đó nhấn **Another server** (Máy chủ khác) trên thẻ báo xấu. [Ý nghĩa các thẻ](check-connection.vi.md).
- **On, without a server (Đang bật, không dùng máy chủ):** không có máy chủ ở giữa nên chỉ vượt qua được một phần các chặn. Nhấn **Connect through a server** (Kết nối qua máy chủ).

## 4. Một VPN khác hoặc bộ lọc web

Hai VPN sẽ cản trở nhau. [Tắt VPN kia đi](turn-off-vpn.vi.md). VPN công ty thì khác: cứ để nó bật và đừng tắt nó. Phần mềm diệt virus có bộ lọc web riêng cũng có thể gây cản trở.

## 5. Chỉ một chương trình hoặc một trang web

- Một chương trình không mở được, nhưng trình duyệt mở được: bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md).
- Một trang web không mở được: nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi **Find out why a site does not open** (Tìm hiểu vì sao trang web không mở được). Có thể chính trang web từ chối địa chỉ của máy chủ.
- Trình duyệt không mở được, nhưng chương trình khác mở được: tắt các tiện ích proxy hoặc VPN trong trình duyệt.

Trên điện thoại Android, mở **Thêm → Trợ giúp → Mọi thứ ổn chứ**: mục này cho biết nên sửa gì trước. Có thông báo khác trên màn hình? Tìm thông báo đó trong [Không hoạt động](it-does-not-work.vi.md).

Máy chủ miễn phí thuộc về người lạ. Trong lúc thử lần lượt từng máy chủ, đừng mở ngân hàng và đừng nhập mật khẩu qua chúng.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
