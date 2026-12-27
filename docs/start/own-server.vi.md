---
layout: guide
lang: vi
title: "Thiết lập máy chủ riêng của bạn"
description: "Thuê một máy chủ nhỏ, ứng dụng sẽ biến nó thành VPN mà không ai khác dùng."
entrance: expert
order: 31
---

# Thiết lập máy chủ riêng của bạn

[English](own-server.md)

Dành cho người có kinh nghiệm. Bạn thuê một máy chủ nhỏ ở nước khác và ứng dụng sẽ thiết lập nó. Không ai khác dùng máy chủ này và toàn bộ tốc độ là của riêng bạn.

> **Cách này khó hơn các hướng dẫn khác.** Bạn cần nhập hai lệnh và trả tiền cho công ty hosting, tức là công ty cho thuê máy chủ. Chưa bao giờ mở Terminal? Hãy nhờ người từng dùng ngồi cạnh hỗ trợ.

**Nút cần nhấn: Set up the server (Thiết lập máy chủ)**

## Trước tiên, thuê máy chủ

1. Mở Terminal trên Mac hoặc PowerShell trên Windows. Nhập `ssh-keygen -t ed25519` rồi nhấn Enter cho đến khi hết câu hỏi. Lệnh này tạo ra một tệp dùng để mở máy chủ thay cho mật khẩu. Nếu máy hỏi có ghi đè không, nhập `n`: bạn đã có tệp đó rồi.
2. Nhập `cat ~/.ssh/id_ed25519.pub`. Bạn sẽ thấy một dòng bắt đầu bằng `ssh-ed25519`. Hãy sao chép dòng đó.
3. Đặt thuê máy chủ nhỏ nhất ở nước ngoài chạy **Debian** hoặc **Ubuntu**. Hãy xem giá theo tháng trước và trả theo tháng, đừng trả theo năm. Dán dòng vừa sao chép vào ô yêu cầu khóa SSH khi đặt thuê.

## Sau đó để ứng dụng thiết lập máy chủ

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi nhấn **For experienced people** (Dành cho người có kinh nghiệm) và **Set up my own server** (Thiết lập máy chủ riêng).
3. Dán địa chỉ máy chủ mới vào **Server address** (Địa chỉ máy chủ). Ở mục **SSH key file on this computer** (Tệp khóa SSH trên máy tính này), nhập `~/.ssh/id_ed25519`.
4. Ở mục **Cover site** (Trang web ngụy trang), nhập một trang web nước ngoài lớn vẫn mở được ở nơi bạn. Người ngoài sẽ thấy trang đó thay vì máy chủ của bạn.
5. Nhấn **See what will change** (Xem những gì sẽ thay đổi). So sánh dấu vân tay với dấu vân tay trên trang web nhà cung cấp hosting. Khác nhau? Hãy dừng tại đây.
6. Nhấn **Set up the server** (Thiết lập máy chủ) rồi chờ chữ **Done** (Xong).
7. Nhấn **Connect** (Kết nối).

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Danh sách thay đổi trên máy chủ và dấu vân tay của nó -->

**Điều cần biết.** Công ty hosting biết ai là người trả tiền và địa chỉ máy chủ có thể bị chặn sau này. Tệp `id_ed25519` mở được máy chủ của bạn: đừng bao giờ gửi nó cho ai.

## Nếu không hoạt động

- **“Could not work with the server.” (Không thể làm việc với máy chủ.)** Kiểm tra lại địa chỉ. Một số công ty dùng tên khác thay cho `root`, ví dụ `ubuntu`: hãy nhập tên đó vào mục **User** (Người dùng).
- **Bạn chỉ nhận được mật khẩu.** Mở bảng điều khiển (console) của máy chủ trên trang web hosting rồi đăng nhập. Chạy lệnh sau và thay `LINE` bằng dòng của bạn: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Trang web hosting không hiện dấu vân tay.** Trong cùng bảng điều khiển đó, chạy `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **“This cover site is not suitable.” (Trang web ngụy trang này không phù hợp.)** Hãy nhập một trang web lớn khác.
- **Đang chạy tốt rồi bỗng dừng.** Nhấn **Check the server** (Kiểm tra máy chủ). Nếu máy chủ vẫn chạy, có thể địa chỉ của nó đã bị chặn: hãy xin nhà cung cấp hosting một địa chỉ khác.
- **Bạn không còn cần nó nữa.** Nhấn **Remove from the server** (Gỡ khỏi máy chủ). Sau đó xóa máy chủ trên trang web hosting, nếu không bạn sẽ tiếp tục bị tính tiền.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
