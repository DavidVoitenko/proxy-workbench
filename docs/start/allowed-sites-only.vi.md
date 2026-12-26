---
layout: guide
lang: vi
title: "Chỉ mở được các trang web được duyệt"
description: "Tìm hiểu xem mạng của bạn có chỉ cho phép truy cập một số trang web hay không và bạn còn có thể thử cách nào."
entrance: both
order: 3
---

# Chỉ mở được các trang web được duyệt

[English](allowed-sites-only.md)

Một số mạng chỉ mở các trang web trong danh sách được duyệt, chẳng hạn như ngân hàng, trang web của cơ quan nhà nước và một vài công ty lớn trong nước. Các trang khác không phản hồi, máy chủ thông thường cũng vậy. Tình trạng này thường xảy ra nhất trên mạng di động.

**Không ai có thể đảm bảo cách thoát khỏi mạng như vậy, ứng dụng này cũng thế.** Điều đó tùy thuộc vào nhà mạng và khu vực, và có thể thay đổi trong ngày.

Khi mọi thứ ngoài một vài trang web đều bị chặn, không ai thoát ra được.

**Nút cần dùng: Kiểm tra xem ở đây chỉ những trang được cho phép có mở được không**

## Trên điện thoại Android

Ứng dụng [Workbench VPN](phone-android.vi.md) kiểm tra mạng của chính điện thoại. Bạn không cần máy tính.

1. Tắt Wi-Fi và mọi VPN khác: lúc này điện thoại dùng mạng di động.
2. Mở ứng dụng và chạm **Thêm**, sau đó chạm **Mạng bị hạn chế**.
3. Chạm **Kiểm tra**.
4. Đọc kết quả. Kết quả cũng sẽ hiển thị trên màn hình chính.
   - **“Mạng bình thường.”** Chạm **Trang chủ** rồi chạm **Kết nối**: chỉ cần nút này.
   - **“Ở đây chỉ mở được trang web được cho phép.”** Tiếp tục từ bước 5.
   - **Không có kết quả rõ ràng.** Tự kiểm tra: nếu trang web ngân hàng mở được nhưng `wikipedia.org` và `github.com` không mở được, tiếp tục từ bước 5.
5. Kết nối với mạng khác, chẳng hạn Wi-Fi ở nhà, rồi chạm **Kết nối**.
6. Không có mạng khác? Chạm **Kết nối** ngay tại đây. Ứng dụng sẽ thử các máy chủ đã lưu trước đó.

**Chuẩn bị trước.** Trên cùng trang đó, bạn có thể xem có bao nhiêu máy chủ dự phòng và thời điểm dự phòng được cập nhật. Nút **Chuẩn bị** thu thập ngay: hãy làm việc này khi đang dùng mạng bình thường. Ứng dụng cũng tự cập nhật dự phòng: một lần cho phép dùng máy chủ miễn phí bằng nút **Đã hiểu, kết nối** rồi thỉnh thoảng mở ứng dụng khi dùng Wi-Fi. Mỗi ngày một lần, ứng dụng cập nhật dự phòng gồm tối đa 100 máy chủ đang hoạt động, nếu có danh sách dành cho mạng như vậy.

## Trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Trên điện thoại, tắt Wi-Fi và mọi VPN, rồi bật điểm phát sóng (trên iPhone, **Điểm truy cập cá nhân**). Kết nối máy tính với điểm phát sóng: lúc này máy tính dùng mạng di động.
2. Mở Proxy Workbench và chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải ứng dụng](https://proxyworkbench.com/download.vi.html) rồi [mở ứng dụng an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi nhấn **Find out why a site does not open** (Tìm hiểu lý do trang web không mở được).
4. Nhấn **Check whether only allowed sites open here** (Kiểm tra xem ở đây chỉ những trang được cho phép có mở được không) và đọc kết quả.
   - **“This network has no allowed list.”** (“Mạng này không có danh sách cho phép.”) Chỉ cần [một nút](connect.vi.md).
   - **“Only sites from an allowed list open on this network now.”** (“Hiện mạng này chỉ mở các trang web trong danh sách được phép.”) Tiếp tục từ bước 5.
   - **Không có kết quả rõ ràng.** Hiện ứng dụng biết các trang web được duyệt ở ba quốc gia. Ở nơi khác, hãy tự kiểm tra: nếu trang web ngân hàng mở được nhưng `wikipedia.org` và `github.com` không mở được, tiếp tục từ bước 5.
5. Kết nối với mạng khác, chẳng hạn Wi-Fi ở nhà, rồi nhấn **Connect** (Kết nối). Mạng ở nhà thường không có danh sách như vậy.
6. Không có mạng khác? Nhấn **Connect** (Kết nối) ngay tại đây. Ứng dụng sẽ thử các máy chủ đã lưu trước đó.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Kết quả kiểm tra danh sách trang web được phép" width="440">

Bạn dùng iPhone và không có máy tính bên cạnh? Nếu trang web ngân hàng mở được trên điện thoại nhưng `wikipedia.org` và `github.com` không mở được, có vẻ mạng dùng danh sách như vậy.

## Chuẩn bị khi mạng vẫn truy cập được

Khi dùng mạng như vậy, bạn không thể tải thêm gì xuống, nên ứng dụng trên máy tính lưu sẵn các máy chủ.

1. Nhấn **Connect** (Kết nối) một lần và cho phép dùng máy chủ miễn phí bằng nút **Got it, connect** (Đã hiểu, kết nối).
2. Thỉnh thoảng mở ứng dụng. Mỗi ngày một lần, ứng dụng cập nhật dự phòng gồm tối đa 200 máy chủ đang hoạt động và lưu trên máy tính.
3. Chia sẻ dữ liệu dự phòng với người thân: [chuyển ứng dụng khi không có mạng](without-internet.vi.md).

Khi mạng còn truy cập được, không ai biết máy chủ nào trong số đó sẽ kết nối được sau khi mạng bị chặn. Một số máy chủ kết nối được, đôi khi không máy chủ nào kết nối được.

## Cách cuối cùng: máy chủ đầu vào của riêng bạn

Bạn thuê hai máy chủ, một ở nước ngoài và một trong nước. Việc này tốn tiền, và mỗi địa chỉ không kết nối được cũng khiến bạn mất tiền. Công ty lưu trữ trong nước biết ai thuê máy chủ và có thể phải cung cấp thông tin cho chính quyền. Quy định khác nhau tùy quốc gia: hãy tìm hiểu quy định tại nơi bạn ở trước. [Cách hoạt động](own-entry-server.vi.md)

## Nếu cách này không hiệu quả

- **Kết quả kiểm tra không rõ ràng.** Hiện tại, điều đó thường xảy ra ở hầu hết các quốc gia: hãy tự kiểm tra như mô tả ở trên. Nếu không, đợi vài phút rồi thử lại, các giới hạn có thể xuất hiện rồi biến mất.
- **Hôm qua vẫn dùng được.** Danh sách thay đổi. Hãy thử lại bằng mạng khác.
- **Bạn chỉ cần gọi điện hoặc nhắn tin.** Cuộc gọi điện thoại thông thường và SMS không cần mạng.

Có điều gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
