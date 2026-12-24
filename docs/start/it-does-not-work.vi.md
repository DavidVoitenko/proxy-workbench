---
layout: guide
lang: vi
title: "Không hoạt động: giờ phải làm gì"
description: "Tìm thông báo ứng dụng hiển thị và xem cần nhấn nút nào."
entrance: both
order: 30
---

# Không hoạt động: giờ phải làm gì

[English](it-does-not-work.md)

Trên máy tính, chọn **Internet** ở bên trái và xem dòng chữ lớn. Dòng này cho biết điều gì đang xảy ra. Trên điện thoại Android, bắt đầu từ mục [Mọi thứ ổn chứ](#mọi-thứ-ổn-chứ). Không thấy **Internet** ở bên trái? Tải phiên bản 4.0.0 trở lên từ [trang tải xuống](https://davidvoitenko.github.io/proxy-workbench/download.vi.html).

Chương trình trên máy tính chưa có tiếng Việt và hiển thị bằng tiếng Anh. Các tên trong hướng dẫn này trông như sau:

- Dòng chữ lớn: **Not connected** (Đã ngắt kết nối), **Looking for a server** (Đang tìm máy chủ), **You are connected** (Đã kết nối), **On, without a server** (Đang bật, không dùng máy chủ), **Weak connection** (Kết nối yếu), **Not yet** (Chưa được), **No internet** (Không có Internet)
- Các nút và từ khác: **Try again** (Thử lại), **All ways and settings** (Tất cả cách và cài đặt), **Find out why a site does not open** (Tìm hiểu vì sao trang web không mở được), **For experienced people** (Dành cho người có kinh nghiệm), **My servers** (Máy chủ của tôi), **Check all** (Kiểm tra tất cả), **Does not work** (Không hoạt động), **Connect** (Kết nối), **Disconnect** (Ngắt kết nối), **Details** (Chi tiết), **Restore the settings** (Khôi phục cài đặt), **Advanced mode** (Chế độ nâng cao), **How it works** (Cách hoạt động), **Report a problem** (Báo cáo sự cố), **Copy report** (Sao chép báo cáo)

**Nút cần nhấn: Thử lại**

## Dòng chữ cho biết gì

| Bạn thấy | Cần làm gì |
| --- | --- |
| **Đã ngắt kết nối** | Nhấn nút tròn lớn. |
| **Đang tìm máy chủ** hơn ba phút | Nhấn nút để dừng, rồi nhấn lại. |
| **Đã kết nối** hoặc **Đang bật, không dùng máy chủ**, nhưng trang web vẫn không mở | Tải lại trang. Vẫn không mở? Nhấn **Tất cả cách và cài đặt**, rồi **Tìm hiểu vì sao trang web không mở được** và [nhập địa chỉ trang](site-does-not-open.md). |
| **Kết nối yếu** | Chờ một phút. Ứng dụng đang chọn máy chủ khác. |
| **Chưa được** | Nhấn **Thử lại**, rồi thử Wi-Fi khác hoặc điểm phát sóng của điện thoại. |
| **Không có Internet** | Kiểm tra Wi-Fi hoặc cáp. Ứng dụng không thể giúp khi hoàn toàn không có Internet. |

## Proxy riêng không phản hồi

1. Nhấn **Tất cả cách và cài đặt**, rồi **Dành cho người có kinh nghiệm** và **Máy chủ của tôi**.
2. Nhấn **Kiểm tra tất cả**. Proxy hoặc máy chủ đang hoạt động sẽ hiện thời gian, chẳng hạn **84 ms**.
3. Tất cả đều báo **Không hoạt động**? Hỏi người bán xin proxy khác, hoặc xóa chúng, quay lại **Internet** rồi nhấn **Kết nối**: ứng dụng sẽ tìm máy chủ miễn phí.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Danh sách máy chủ sau khi kiểm tra, có thời gian phản hồi và dấu báo Không hoạt động -->

## Internet mất hoàn toàn

Chụp ảnh phần này ngay bây giờ: khi không có Internet, bạn sẽ không mở được trang này.

1. Mở Proxy Workbench và chọn **Internet**. Ứng dụng báo cài đặt mạng của máy tính chưa được khôi phục? Nhấn **Chi tiết**, rồi **Khôi phục cài đặt**. Nếu nút lớn ghi **Ngắt kết nối**, hãy nhấn nút đó.
2. Ứng dụng không khởi động? Tắt proxy bằng tay.
   - **Windows:** mở **Cài đặt → Mạng và Internet → Proxy**. Trong phần **Thiết lập proxy thủ công**, tắt **Dùng máy chủ proxy**. Trên Windows 11, trước tiên nhấn nút bên cạnh mục này và kết thúc bằng cách nhấn **Lưu**.
   - **macOS:** mở **Cài đặt hệ thống → Mạng**, chọn kết nối của bạn, rồi **Chi tiết → Proxy**. Tắt **Proxy web (HTTP)** và **Proxy web bảo mật (HTTPS)** rồi nhấn **OK**.

## Mọi thứ ổn chứ

Trong ứng dụng Android, mở **Thêm**, rồi **Trợ giúp** và chạm vào dòng đầu tiên **Mọi thứ ổn chứ**. Dòng này cũng xuất hiện sau khi kết nối thất bại, trong mục **Cách khác**.

1. Chạm **Kiểm tra**.
2. Ứng dụng lần lượt kiểm tra Internet, đồng hồ, loại mạng, VPN khác, quyền VPN, danh sách máy chủ, dữ liệu dự phòng, việc khởi động bộ kết nối, kết nối hiện tại, quy tắc pin, thông báo, dung lượng trống, phiên bản mới và lỗi gần nhất.
3. Mỗi dòng hiển thị trạng thái và một nút nếu ứng dụng có thể giúp. Ở cuối có một câu ngắn cho biết nên làm gì trước.
4. Nếu muốn viết cho dự án, chạm **Sao chép báo cáo**. Nội dung không có địa chỉ, tên mạng, trang web hay ứng dụng.

Khi bạn ẩn địa chỉ hoặc dùng bảo vệ hai lớp, ứng dụng sẽ bỏ qua việc kiểm tra mạng trực tiếp trừ khi bạn đồng ý.

## Hỏi mọi người

1. Bật **Chế độ nâng cao**, mở **Cách hoạt động** và nhấn **Báo cáo sự cố**.
2. Mô tả những gì bạn đã làm rồi nhấn **Sao chép báo cáo**.
3. Đăng nội dung đó lên [trang thảo luận của dự án](https://github.com/DavidVoitenko/proxy-workbench/discussions). Bạn có thể viết bằng bất kỳ ngôn ngữ nào. Bạn cần tài khoản GitHub miễn phí và trang web này dùng tiếng Anh.

Ai cũng có thể đọc nội dung đó, vì vậy đừng bao giờ đăng liên kết, mật khẩu hoặc địa chỉ máy chủ của bạn.

## Nếu vẫn chưa được

- **Hệ thống không cho mở ứng dụng.** Xem [cách mở ứng dụng an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Có quá ít proxy.** Xem [Tìm proxy miễn phí đang hoạt động](find-free-proxies.md).
- **Ứng dụng trên điện thoại không hoạt động.** Xem [Android](phone-android.vi.md#nếu-không-hoạt-động) hoặc [iPhone](phone-iphone.md#if-it-did-not-work).

Có gì đó không hoạt động? Hỏi AI hoặc [viết cho dự án](https://github.com/DavidVoitenko/proxy-workbench/discussions).
