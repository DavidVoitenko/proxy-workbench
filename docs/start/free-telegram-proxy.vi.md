---
layout: guide
lang: vi
title: "Proxy miễn phí đang hoạt động cho Telegram"
description: "Mở proxy SOCKS5 hoặc MTProto đã qua kiểm tra trong Telegram, dùng cầu nối cục bộ trên máy tính hoặc kết nối VPN."
entrance: open
order: 7.5
---

# Proxy miễn phí đang hoạt động cho Telegram

[English](free-telegram-proxy.md)

## Mở proxy trong Telegram

1. Vào trang [Proxy miễn phí cho Telegram](https://proxyworkbench.com/telegram-proxy.vi.html). Xem thời điểm kiểm tra danh sách.
2. Nhấn **Mở trong Telegram** rồi xác nhận bằng nút **Kết nối proxy** trong ứng dụng. Nếu ứng dụng không mở, hãy thử **Mở qua t.me**.
3. Để lưu proxy dự phòng, hãy chọn **Thêm từng proxy**. Mỗi lần nhấn sẽ mở một trong ba proxy nhanh nhất hiện có. Xác nhận trong Telegram rồi quay lại trang để thêm proxy tiếp theo. Mỗi lần chỉ có một proxy hoạt động.

Chủ proxy có thể thấy địa chỉ IP và thời điểm bạn kết nối. Telegram mã hóa tin nhắn nên chủ proxy không đọc được nội dung. Đừng bao giờ chia sẻ mã đăng nhập.

Nếu proxy MTProto này có kênh được quảng bá, bạn sẽ thấy kênh đó trong danh sách trò chuyện. Chúng tôi không thể kiểm tra điều này trước khi đăng nhập. Bạn có thể đổi hoặc tắt proxy.

## Nếu không nhận được tin nhắn nữa

Chọn một proxy dự phòng đã lưu trong phần cài đặt proxy của Telegram. Hoặc quay lại trang, nhấn **Tiếp theo**, mở địa chỉ mới rồi xác nhận lại. Nếu không có proxy nào phản hồi, hãy tải lại trang để xem có danh sách mới không hoặc thử cầu nối cục bộ bên dưới.

## Tắt hoặc xóa proxy

Trên điện thoại, vào **Cài đặt → Dữ liệu và lưu trữ → Cài đặt proxy**. Trong Telegram Desktop, vào **Cài đặt → Nâng cao → Loại kết nối**.

Tắt **Sử dụng proxy** hoặc chọn **Tắt proxy**. Để xóa địa chỉ đã lưu, mở menu của địa chỉ đó rồi chọn **Xóa**. Cài đặt của các ứng dụng khác không thay đổi.

## Cách chúng tôi kiểm tra danh sách

Công cụ kiểm tra trên GitHub gửi yêu cầu ban đầu của Telegram qua từng proxy SOCKS5 hoặc MTProto hai lần, cách nhau ít nhất 10 giây. Trang hiển thị tối đa 20 địa chỉ cùng thời gian phản hồi của lần chậm hơn ở mỗi địa chỉ. Kết quả trên mạng của bạn có thể khác. Quá trình kiểm tra dừng trước khi đăng nhập, không thử cuộc gọi và không xác minh danh tính máy chủ.

Các danh sách công khai do [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) và [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)) cung cấp.

## Cầu nối cục bộ trên máy tính, không cần máy chủ bên thứ ba

Cách này phù hợp nhất khi bạn nhắn tin trên máy tính và không muốn chuyển lưu lượng qua máy chủ của người lạ.

1. Mở Proxy Workbench và chọn **Internet**.
2. Mở **Tất cả cách và cài đặt → Cách miễn phí: không cần máy chủ, Telegram → Telegram**.
3. Nhấn **Bật cho Telegram**, sau đó nhấn **Mở trong Telegram**.
4. Trong Telegram, nhấn **Kết nối proxy** (`127.0.0.1`). Giữ Proxy Workbench chạy trong khi trò chuyện.

Xem đầy đủ các bước và cách tắt trong [Khôi phục kết nối Telegram](telegram.vi.md).

## Cách khác để tìm proxy SOCKS5

Các danh sách này dựa trên kết quả kiểm tra qua web. Bạn vẫn cần thử proxy trong Telegram.

- **Trên trang cập nhật thường xuyên:** mở [servers.html](https://proxyworkbench.com/servers.vi.html#links-proxies) và sao chép `proxies/socks5.txt`. GitHub kiểm tra và cập nhật danh sách mỗi 3 giờ. Nếu không mở được GitHub, hãy dùng liên kết **bản phản chiếu**. Dán một địa chỉ vào phần cài đặt proxy của Telegram.
- **Trong ứng dụng máy tính:** chọn **Kiểm tra → Cài đặt khác**, chọn **Trang web Telegram** trong mục **Bạn cần gì?** rồi nhấn **Tìm**. Nhấn **Sao chép** để sao chép danh sách địa chỉ còn hoạt động hoặc bật **Cổng kết nối** (`127.0.0.1:8899`) rồi nhấn **Mở trong Telegram Desktop**. Xem [Tìm proxy miễn phí](find-free-proxies.vi.md) và [Một địa chỉ cho chương trình của tôi](one-address.vi.md).
- **Trên điện thoại Android:** trong **Workbench VPN**, mở **Thêm → Proxy miễn phí → Tìm proxy**, lọc theo **SOCKS5**, sao chép một địa chỉ rồi dán vào phần cài đặt proxy của Telegram.

## Những điều cần biết về proxy miễn phí cho Telegram

- **Cuộc gọi thoại và video:** **Trang web Telegram** chỉ kiểm tra trang web công khai, không thử cuộc gọi. Hầu hết proxy SOCKS5 miễn phí và cổng cục bộ không chuyển tiếp UDP. Để gọi, hãy kết nối bằng một nút rồi bật [**Toàn bộ máy tính**](whole-computer.vi.md) hoặc dùng **Workbench VPN** trên Android với máy chủ chuyển tiếp được UDP.
- **Thời gian hoạt động ngắn:** proxy miễn phí thường nhanh chóng ngừng hoạt động. Hãy kiểm tra lại ngay trước khi dùng.
- **An toàn:** người lạ vận hành các proxy miễn phí. Proxy Workbench không bao giờ yêu cầu mã đăng nhập hay mật khẩu Telegram của bạn ([Câu hỏi thường gặp của Telegram](https://telegram.org/faq)). Telegram vẫn tự mã hóa tin nhắn như thường lệ.
- **Proxy riêng:** nếu bạn có danh sách SOCKS5 hoặc MTProto riêng, xem [Chuyển cài đặt SOCKS5 và MTProto cá nhân](../gateway/telegram-profile.md).

Bạn gặp trục trặc? Hãy hỏi AI hoặc nhắn cho nhóm dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
