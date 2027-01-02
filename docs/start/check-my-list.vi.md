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

**Nút cần nhấn: Tìm**

## Cách làm

1. Mở Proxy Workbench rồi chọn **Nguồn** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Tắt **Mọi danh sách công khai**. Giờ ứng dụng sẽ không thêm gì từ các danh sách mở nữa.
3. Mở **Cài đặt khác**. Ở mục **Thêm danh sách của riêng bạn**, dán các proxy của bạn, mỗi dòng một địa chỉ. Định dạng trông như `203.0.113.5:8080` hoặc `socks5://203.0.113.5:1080`. Bạn cũng có thể nhấn **↑ Chọn tệp TXT**.
4. Chọn **Kiểm tra** ở bên trái.
5. Nhập địa chỉ của trang web mà bạn được phép kiểm tra.
6. Nhấn **Tìm**. Dòng bên dưới sẽ đếm số proxy đang hoạt động.
7. Nhấn **Sao chép** để lấy danh sách, hoặc chọn **Proxy** ở bên trái để xem tốc độ của từng proxy.

![Trang Nguồn: các danh sách công khai theo nhóm, mỗi nhóm có một công tắc](../assets/screenshots/open/sources.webp)

## Proxy giả mạo trang web

Một số proxy miễn phí hiển thị bản giả của trang web thay vì trang thật để đọc những gì bạn nhập. Ứng dụng tự tìm chúng: nó hỏi mỗi proxy mở được trang của bạn lấy chứng chỉ của hai trang web nổi tiếng. Proxy nào trả chứng chỉ giả sẽ bị đưa vào **Lỗi** với lý do “Giả mạo trang web: hiển thị chứng chỉ giả”. Đừng dùng proxy đó ngay cả với các trang không cần mật khẩu.

## Nếu không hoạt động

- **Proxy của bạn có tên đăng nhập và mật khẩu.** Danh sách này không nhận loại đó. Hãy dùng [Proxy của tôi](own-proxy.vi.md) để kết nối qua chúng, hoặc [Proxy cá nhân](../proxies/personal.md) để kiểm tra nhiều proxy.
- **Ứng dụng dừng ở 20.** Trên trang **Kiểm tra**, mở **Cài đặt khác** rồi nhập số lượng proxy trong danh sách của bạn vào ô **Dừng sau khi tìm thấy**.
- **Không tìm thấy proxy nào.** Chọn **Proxy** ở bên trái, mở **Cài đặt khác** rồi chọn **Lỗi** để xem lý do. Nếu các dòng không ghi giao thức, hãy mở **Cài đặt khác** trong **Nguồn** rồi đánh dấu **Thử HTTP, SOCKS4 và SOCKS5 cho địa chỉ không có giao thức**.
- **Có những địa chỉ không phải của bạn.** Ứng dụng nhớ những địa chỉ nó đã thu thập trước đó.
- **Không kịp kiểm tra hết.** Cách kiểm tra nhanh này dừng sau ba phút. Với danh sách dài, hãy dùng biểu mẫu đầy đủ dưới mục **Cài đặt khác** trên trang **Kiểm tra**. [Sách hướng dẫn](../program/manual.en.md#check) có giải thích cách dùng.
- **Tên các mục ở bên trái khác đi.** Chế độ **Nâng cao** đang bật. Nhấn vào nút đó ở phía trên để quay lại giao diện đơn giản như trên trang này.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
