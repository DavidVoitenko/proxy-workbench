---
layout: guide
lang: vi
title: "VPN miễn phí cho sinh viên trên thiết bị cá nhân"
description: "Mở tài liệu học tập công khai trên laptop hoặc điện thoại cá nhân không cần tài khoản hay thẻ ngân hàng, vẫn tôn trọng quy định mạng trường học."
entrance: open
order: 68
---

# VPN miễn phí cho sinh viên trên thiết bị cá nhân

[English](free-vpn-for-students.md)

Proxy Workbench miễn phí, mã nguồn mở và không yêu cầu tài khoản hay thẻ ngân hàng, nên học sinh, sinh viên có thể dùng trên laptop và điện thoại cá nhân ở nơi quy định địa phương cho phép. Trên máy tính do trường học hoặc đại học quản lý, hãy tuân thủ quy định mạng trường và nhờ bộ phận IT xem xét các trang học tập bị chặn thay vì tự vượt bộ lọc.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.vi.html">Tải Proxy Workbench</a></p>

## Cách dùng an toàn cho việc học

1. Kiểm tra quy định mạng của trường học hoặc đại học trước ([Ở nơi làm việc](use-at-work.vi.md), [Giáo viên và thủ thư](teachers-and-libraries.vi.md)).
2. Với tạp chí và bài nghiên cứu, hãy thử quyền truy cập chính thức trước: proxy thư viện của trường, [eduroam](https://eduroam.org/), [OpenAthens](https://www.openathens.net/), hoặc bản truy cập mở hợp pháp qua [Unpaywall](https://unpaywall.org/).
3. Trên thiết bị cá nhân, tải Proxy Workbench từ [trang tải xuống](https://proxyworkbench.com/download.vi.html) (hoặc nạp [tiện ích trình duyệt](extension.vi.md) nếu bạn chỉ cần dùng trình duyệt).
4. Nếu bạn cũng đang chạy VPN của trường đại học, hãy tắt **Entire computer** (Toàn bộ máy tính) và đưa cổng thông tin cùng tên miền thư viện trường vào mục **Everything except** (Tất cả ngoại trừ) ([hướng dẫn VPN đại học](university-vpn.vi.md)).
5. Nhấn **Connect** (Kết nối) để xem các trang tài liệu công khai, và nhấn **Disconnect** (Ngắt kết nối) trước khi đăng nhập thi cử, cổng trường, email hoặc ngân hàng.

Đừng bao giờ nhập mật khẩu, tài khoản thi hoặc tài liệu cá nhân qua máy chủ miễn phí của người lạ ([Có an toàn không?](is-it-safe.vi.md)). Với tài khoản cá nhân và việc học hằng ngày, [máy chủ của riêng bạn](own-server.vi.md) ổn định và riêng tư hơn.

## Có dùng chung với VPN của trường đại học được không?

Có, ở chế độ chỉ dành cho trình duyệt. Hãy tắt **Entire computer** (Toàn bộ máy tính), thêm tất cả tên miền của trường vào **All ways and settings → Choose which sites go through the connection → Everything except** (Tất cả cách và cài đặt → Chọn trang web đi qua kết nối → Tất cả ngoại trừ), nhấn **Save** (Lưu), và tắt **Always hide my address** (Luôn ẩn địa chỉ của tôi) ([hướng dẫn từng bước](university-vpn.vi.md)).

## Nếu trang học tập bị chặn trên máy tính của trường thì sao?

Đừng vượt bộ lọc trên máy tính do trường học hoặc đại học quản lý. Hãy gửi đường dẫn chính xác và tên môn học cho bộ phận IT hoặc thủ thư bằng mẫu thư có sẵn trong [Trang web bị chặn trên mạng trường học hoặc đại học](school-or-university-block.vi.md).

## Làm bài thi hoặc đăng nhập cổng trường qua máy chủ miễn phí có an toàn không?

Không. Máy chủ miễn phí thuộc về người lạ, họ có thể thấy địa chỉ IP của bạn và tên các trang bạn mở. Luôn ngắt kết nối hoặc đưa tên miền trường vào **Everything except** (Tất cả ngoại trừ) trước khi đăng nhập.

## Nếu không hoạt động

- **Cổng trường từ chối kết nối.** Thêm tất cả tên miền phụ của trường vào **Everything except** (Tất cả ngoại trừ), lưu lại rồi tải lại trang.
- **Laptop được quản lý chặn cài đặt hoặc cài đặt proxy.** Hãy nhờ bộ phận IT của trường thay vì cố ghi đè chính sách thiết bị.
- **Wi-Fi trường yêu cầu đăng nhập.** Mở một trang web bất kỳ trên trình duyệt và đăng nhập trước; ứng dụng sẽ tự tiếp tục tìm kiếm sau đó.
- **Mạng chỉ cho mở các trang được phép.** Xem những gì vẫn dùng được trong [Chỉ mở được trang được phép](allowed-sites-only.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
