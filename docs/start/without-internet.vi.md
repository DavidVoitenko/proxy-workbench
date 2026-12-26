---
layout: guide
lang: vi
title: "Chuyển ứng dụng khi không có Internet"
description: "Đưa ứng dụng và máy chủ của bạn cho người ở gần: qua Wi-Fi, bằng mã hoặc qua USB."
entrance: open
order: 15
---

# Chuyển ứng dụng khi không có Internet

[English](without-internet.md)

Người kia không mở được trang tải xuống. Hãy tự đưa ứng dụng và các máy chủ đang hoạt động cho họ.

> **Có ai đó đưa ứng dụng cho bạn?** Chỉ nhận từ người bạn quen biết. Một chương trình từ người lạ có thể làm bất cứ điều gì trên thiết bị của bạn.

**Nút cần dùng: Chia sẻ ứng dụng**

## Ở cùng một phòng: qua Wi-Fi

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt), sau đó nhấn **Share the app** (Chia sẻ ứng dụng). Mở **GitHub does not open?** (Không mở được GitHub?) rồi nhấn **Give it without internet** (Đưa khi không có Internet).
3. Trong mục **Add the app for** (Thêm ứng dụng cho), chọn hệ điều hành của thiết bị kia.
4. Nhấn **Share over Wi-Fi** (Chia sẻ qua Wi-Fi). Bạn sẽ thấy một mã QR và một dãy số.
5. Người kia kết nối vào cùng mạng Wi-Fi, hướng camera vào mã QR rồi mở trang. Trình duyệt có thể cảnh báo về chứng chỉ: điều đó là bình thường vì trang nằm trên máy tính của bạn. Sau đó họ nhập dãy số.
6. Họ tải ứng dụng từ trang đó rồi mở lên.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Mã QR và dãy số dành cho thiết bị kia" width="440">

Từ điện thoại Android thì ngắn hơn: chạm **Thêm**, sau đó chạm **Chia sẻ ứng dụng**, **Không mở được GitHub?** và **Chia sẻ qua Wi-Fi**. Mạng Wi-Fi không cần có Internet, chỉ cần điểm phát sóng của điện thoại là đủ.

## Chép bằng USB

1. Tải ứng dụng cho máy tính kia từ [trang tải xuống](https://proxyworkbench.com/download.vi.html). [So sánh mã kiểm tra](../program/download-warnings.md#step-2-compare-the-checksum) rồi chép tệp vào USB.
2. Mở Proxy Workbench, chọn **Internet**, rồi vào **All ways and settings** (Tất cả cách và cài đặt) và **Share the app** (Chia sẻ ứng dụng). Mở **GitHub does not open?** (Không mở được GitHub?), nhấn **Give it without internet** (Đưa khi không có Internet) rồi chọn máy chủ trong mục **Which servers to give** (Chọn máy chủ muốn đưa).
3. Nhấn **Make a file** (Tạo tệp). Bạn sẽ thấy một tệp có đuôi `.pwopen` và một mật khẩu.
4. Chép tệp đó vào USB. Ghi mật khẩu ra giấy và cất riêng.
5. Trên máy tính kia, chép cả hai tệp từ USB sang rồi [mở ứng dụng an toàn](../program/download-warnings.md#step-3-open-the-file).
6. Trong ứng dụng ở đó, mở cùng mục: **Share the app → GitHub does not open? → Give it without internet** (Chia sẻ ứng dụng → Không mở được GitHub? → Đưa khi không có Internet). Nhấn **I was given a file** (Tôi được đưa một tệp), chọn tệp có đuôi `.pwopen` rồi nhập mật khẩu.
7. Nhấn **Check the file** (Kiểm tra tệp), rồi nhấn **Add the servers and save the files** (Thêm máy chủ và lưu tệp). Giờ nhấn **Connect** (Kết nối).

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Tệp đã được lưu và ứng dụng hiển thị mật khẩu của tệp -->

**Điều cần biết.** Ai nhận được máy chủ của bạn sẽ sử dụng chúng giống như bạn. Chỉ đưa cho người bạn tin tưởng.

## Nếu không hoạt động

- **Bạn không tìm thấy tệp đã lưu.** Nhấn **Copy** (Sao chép) bên cạnh đường dẫn tệp. Trên Mac, nhấn Cmd+Shift+G trong Finder rồi dán vào. Trên Windows, dán vào thanh địa chỉ của thư mục, xóa tên tệp ở cuối rồi nhấn Enter.
- **Máy tính kia báo thiếu một phần của ứng dụng.** Có thể phần mềm diệt virus đã xóa nó: [cách xử lý](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Hoặc nhấn **Take it from a file** (Lấy từ tệp) rồi chọn tệp `.pwopen` nếu bạn đã đưa ứng dụng cho hệ điều hành đó vào tệp.
- **Mật khẩu không khớp.** Đối chiếu với tờ giấy theo từng nhóm. Mật khẩu không bao giờ chứa các chữ cái I, L, O hoặc U.
- **Trình duyệt cảnh báo về chứng chỉ của trang.** Điều đó là bình thường vì trang nằm trên máy tính của bạn. Hãy đối chiếu dãy số.
- **Người kia dùng iPhone.** Xem [Kết nối iPhone](phone-iphone.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
