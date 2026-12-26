---
layout: guide
lang: vi
title: "Kiểm tra tốc độ và địa chỉ"
description: "Một nút cho biết máy chủ nhanh thế nào, các trang web thấy địa chỉ ra sao và có dữ liệu nào đi ngoài VPN hay không."
entrance: open
order: 13
---

# Kiểm tra tốc độ và địa chỉ

[English](check-connection.md)

Bạn đã kết nối và muốn biết máy chủ có ổn không? Một nút sẽ trả lời ba câu hỏi: máy chủ có nhanh không, các trang web có chấp nhận địa chỉ đó không, và có dữ liệu nào đi ngoài VPN không.

**Nút cần nhấn: Speed and cleanliness (Tốc độ và độ sạch)**

## Trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download). Nhấn **Connect** (Kết nối).
2. Nhấn **Speed and cleanliness** (Tốc độ và độ sạch). Ba thẻ sẽ lần lượt điền kết quả, thường trong vòng nửa phút.
3. Có thẻ báo xấu? Nhấn **Another server** (Máy chủ khác) ngay trên thẻ đó. Ứng dụng sẽ chuyển sang máy chủ tiếp theo rồi kiểm tra lại.

<img src="../assets/screenshots/open/speed-check.webp" alt="Ba thẻ: tốc độ, địa chỉ sạch, rò rỉ" width="440">

## Trên điện thoại Android

1. Trong [Workbench VPN](phone-android.vi.md), chờ thấy **Đã kết nối**, sau đó chạm **Thêm** rồi **Tốc độ và địa chỉ**. Thẻ hiển thị lưu lượng trên trang chính cũng mở cùng trang này.
2. Chạm **Kiểm tra**. Quá trình mất khoảng nửa phút và tốn tối đa 25 MB. Khi dùng dữ liệu di động, ứng dụng sẽ hỏi trước.
3. Kết quả không tốt? Chạm **Máy chủ khác** rồi chọn quốc gia hoặc máy chủ khác.

## Ý nghĩa của từng mục

- **Tốc độ.** Mức cao nhất đủ xem video 4K, **Tốt** đủ xem video HD, **Chậm** chỉ phù hợp đọc web và nhắn tin.
- **Địa chỉ sạch.** Địa chỉ của máy chủ có nằm trong danh sách đen không, và các trang web có nhận ra đó là VPN không? Với máy chủ miễn phí thì thường là có: ChatGPT và các trang mua sắm có thể yêu cầu bạn xác nhận không phải robot. Nằm trong danh sách đen? Hãy chọn máy chủ khác.
- **Rò rỉ.** Các trang web có thấy địa chỉ thật của bạn ngoài VPN không? Thấy **Có rò rỉ**: hãy kết nối lại. Vẫn còn? Hãy chọn máy chủ khác.
- **Không xác định được, chưa rõ, chưa kiểm tra.** Đây không phải lỗi của máy chủ: một dịch vụ không trả lời hoặc hai dịch vụ đưa ra kết quả khác nhau. Hãy thử lại sau.

**Điều cần biết.** Địa chỉ sạch không biến máy chủ của người lạ thành đáng tin: đừng nhập mật khẩu hoặc mở ngân hàng qua máy chủ miễn phí. Ứng dụng hỏi các dịch vụ bên ngoài về địa chỉ của máy chủ. Xem danh sách các dịch vụ đó tại trang [Quyền riêng tư](../privacy.md).

## Nếu không hoạt động

- **Mọi thứ đều chậm dù đổi máy chủ nào.** Ngắt kết nối rồi kiểm tra lại. Khi đó ứng dụng sẽ đo mạng Internet thông thường của bạn.
- **Một trang web từ chối bạn dù địa chỉ sạch.** Có thể trang đó chặn mọi địa chỉ từ trung tâm dữ liệu. [Proxy riêng của bạn](own-proxy.vi.md) có địa chỉ nhà riêng thường giúp ích hơn.
- **Cuộc gọi trong trình duyệt.** Kiểm tra trên điện thoại không thấy được rò rỉ bên trong trình duyệt. Kiểm tra trên máy tính chỉ xem trình duyệt mà bạn dùng để mở kiểm tra.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
