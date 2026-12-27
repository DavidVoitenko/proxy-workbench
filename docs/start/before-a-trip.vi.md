---
layout: guide
lang: vi
title: "Chuẩn bị trước chuyến đi"
description: "Lưu sẵn ứng dụng, máy chủ dự phòng và tệp ngoại tuyến khi mạng thường vẫn còn hoạt động."
entrance: open
order: 35
---

# Chuẩn bị trước chuyến đi

[English](before-a-trip.md)

Bạn sắp đi tới nơi mà trang tải xuống hoặc các máy chủ quen thuộc có thể bị chặn, nên cần chuẩn bị sẵn ứng dụng và máy chủ đang hoạt động trước khi khởi hành.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Cập nhật Proxy Workbench trên máy tính và điện thoại Android khi bạn vẫn có mạng bình thường. Lưu tệp cài đặt vào USB hoặc điện thoại từ [trang tải xuống](https://proxyworkbench.com/download.vi.html) rồi [so sánh mã kiểm tra](../program/download-warnings.md).
2. Mở **Internet → Country** (Quốc gia), trên Android chọn **Quốc gia**, kiểm tra vài quốc gia bạn có thể cần rồi nhấn ngôi sao ở các máy chủ hoạt động để ứng dụng thử chúng trước ([Chọn quốc gia](choose-country.vi.md)).
3. Tạo dự phòng khi đang dùng Wi-Fi bình thường: mở **All ways and settings → Find out why a site does not open** (Tất cả cách và cài đặt → Tìm hiểu lý do trang web không mở được) rồi nhấn **Prepare** (Chuẩn bị). Trên Android, trong mục **Mạng bị hạn chế**, chạm **Chuẩn bị**. Ứng dụng sẽ lưu sẵn các máy chủ hoạt động ([Chỉ mở được các trang web được duyệt](allowed-sites-only.vi.md)).
4. Nếu có máy chủ riêng, hãy thêm trong mục **I have my own proxy** (Tôi có proxy riêng) và xác nhận kết nối được ([Kết nối máy chủ riêng của bạn](i-have-a-key.vi.md)). Máy chủ miễn phí thường lúc có lúc mất và không an toàn cho mật khẩu hay ngân hàng.
5. Tạo tệp sao lưu `.pwopen` ngoại tuyến tại **All ways and settings → Share the app → GitHub does not open? → Give it without internet → Make a file** (Tất cả cách và cài đặt → Chia sẻ ứng dụng → Không mở được GitHub? → Đưa khi không có Internet → Tạo tệp), rồi ghi mật khẩu riêng ra giấy ([Chuyển ứng dụng khi không có Internet](without-internet.vi.md)).
6. Nếu muốn tự động bảo vệ khi dùng Wi-Fi quán cà phê và khách sạn, mở **All ways and settings → Unfamiliar networks** (Tất cả cách và cài đặt → Mạng lạ) rồi bật **Turn the VPN on in networks I have not marked as mine** (Bật VPN trong các mạng tôi chưa đánh dấu là của mình). Trước khi đi, hãy kiểm tra quy định tại nơi đến ([VPN có hợp pháp ở nơi bạn sống không?](is-vpn-legal.vi.md)).

Proxy Workbench chưa tạo được gói du lịch một nút bấm cho từng quốc gia, nên các bước trên giúp bạn tự chuẩn bị sẵn những phần tương tự.

## Nếu không hoạt động

- **Dự phòng trống hoặc đã cũ.** Chạy lại **Prepare** (Chuẩn bị) trên Wi-Fi bình thường trước khi đi, và cho phép dùng máy chủ miễn phí một lần nếu bạn định dùng chúng.
- **Trang tải xuống không mở được sau khi tới nơi.** Cài đặt từ USB hoặc tệp `.pwopen`, hoặc chia sẻ ứng dụng từ thiết bị thứ hai qua Wi-Fi ([Chuyển ứng dụng khi không có Internet](without-internet.vi.md)).
- **Nơi đến hạn chế dùng VPN.** Hãy kiểm tra luật địa phương trước và tắt ứng dụng ở nơi bắt buộc ([VPN có hợp pháp ở nơi bạn sống không?](is-vpn-legal.vi.md)).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
