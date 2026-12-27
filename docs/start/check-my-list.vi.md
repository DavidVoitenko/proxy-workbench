---
layout: guide
lang: vi
title: "Kiểm tra danh sách proxy của tôi"
description: "Dán danh sách của bạn để xem proxy nào mở được trang web bạn cần."
entrance: proxies
order: 21
---

# Kiểm tra danh sách proxy của tôi

[English](check-my-list.md)

Bạn có một danh sách proxy và muốn biết proxy nào mở được trang web bạn cần.

**Nút cần nhấn: Find (Tìm)**

## Cách làm

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Sources** (Nguồn) ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tắt **All public lists** (Tất cả danh sách công khai). Giờ ứng dụng sẽ không thêm gì từ các danh sách mở nữa.
3. Mở **More settings** (Cài đặt thêm). Ở mục **Add your own list** (Thêm danh sách của riêng bạn), dán các proxy của bạn, mỗi dòng một địa chỉ. Định dạng trông như `203.0.113.5:8080` hoặc `socks5://203.0.113.5:1080`. Bạn cũng có thể nhấn **↑ Choose TXT file** (Chọn tệp TXT).
4. Chọn **Check** (Kiểm tra) ở bên trái.
5. Nhập địa chỉ của trang web mà bạn được phép kiểm tra.
6. Nhấn **Find** (Tìm). Dòng bên dưới sẽ đếm số proxy đang hoạt động.
7. Nhấn **Copy** (Sao chép) để lấy danh sách, hoặc chọn **Proxies** (Proxy) ở bên trái để xem tốc độ của từng proxy.

![Trang Sources: các danh sách công khai theo nhóm, mỗi nhóm có một công tắc](../assets/screenshots/open/sources.webp)

## Proxy giả mạo trang web

Một số proxy miễn phí hiển thị bản giả của trang web thay vì trang thật để đọc những gì bạn nhập. Ứng dụng tự tìm chúng: nó hỏi mỗi proxy mở được trang của bạn lấy chứng chỉ của hai trang web nổi tiếng. Proxy nào trả chứng chỉ giả sẽ bị đưa vào **Failed** (Không hoạt động) với lý do “Forges websites: shows a false certificate” (Giả mạo trang web: hiển thị chứng chỉ giả). Đừng dùng proxy đó ngay cả với các trang không cần mật khẩu.

## Nếu không hoạt động

- **Proxy của bạn có tên đăng nhập và mật khẩu.** Danh sách này không nhận loại đó. Hãy dùng [Proxy của tôi](own-proxy.vi.md) để kết nối qua chúng, hoặc [Proxy cá nhân](../proxies/personal.md) để kiểm tra nhiều proxy.
- **Ứng dụng dừng ở 20.** Trên trang **Check** (Kiểm tra), mở **More settings** (Cài đặt thêm) rồi nhập số lượng proxy trong danh sách của bạn vào ô **Stop after finding** (Dừng sau khi tìm thấy).
- **Không tìm thấy proxy nào.** Chọn **Proxies** (Proxy) ở bên trái, mở **More settings** (Cài đặt thêm) rồi chọn **Failed** (Không hoạt động) để xem lý do. Nếu các dòng không ghi giao thức, hãy mở **More settings** (Cài đặt thêm) trong **Sources** (Nguồn) rồi đánh dấu **Try HTTP, SOCKS4 and SOCKS5 for addresses without a protocol** (Thử HTTP, SOCKS4 và SOCKS5 cho địa chỉ không có giao thức).
- **Có những địa chỉ không phải của bạn.** Ứng dụng nhớ những địa chỉ nó đã thu thập trước đó.
- **Chưa kiểm tra hết kịp thời gian.** Cách kiểm tra nhanh này dừng sau ba phút. Với danh sách dài, hãy dùng biểu mẫu đầy đủ dưới mục **More settings** (Cài đặt thêm) trên trang **Check** (Kiểm tra). [Sách hướng dẫn](../program/manual.en.md#check) có giải thích cách dùng.
- **Tên các mục ở bên trái khác đi.** **Advanced mode** (Chế độ nâng cao) đang bật. Nhấn vào nút đó ở phía trên để quay lại giao diện đơn giản như trên trang này.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
