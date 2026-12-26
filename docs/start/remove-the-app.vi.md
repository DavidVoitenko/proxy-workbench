---
layout: guide
lang: vi
title: "Gỡ ứng dụng"
description: "Một nút trả lại cài đặt cũ cho máy tính. Sau đó bạn xóa chương trình."
entrance: both
order: 5
---

# Gỡ ứng dụng

[English](remove-the-app.md)

Bạn không còn cần Proxy Workbench? Trước tiên hãy để ứng dụng trả lại cài đặt gốc cho máy tính, rồi mới xóa.

**Nút cần nhấn: Remove everything from this computer (Gỡ mọi thứ khỏi máy tính này)**

## Trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở ứng dụng rồi chọn **Internet** ở bên trái. Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi nhấn **Remove everything from this computer** (Gỡ mọi thứ khỏi máy tính này).
2. Nhấn **Put everything back** (Đưa mọi thứ về như cũ). Ứng dụng sẽ ngắt kết nối, trả lại cài đặt Internet, đóng quyền truy cập cho thiết bị khác và ngừng tự khởi động cùng máy tính. Ứng dụng sẽ kiểm tra từng mục đó.
3. Chờ dòng **The computer is set up as before.** (Máy tính đã được thiết lập lại như trước.) Dòng nào chưa có dấu tích sẽ nói rõ còn việc gì cần làm.
4. Bạn cũng không còn cần máy chủ, mật khẩu và kết quả của mình? Đánh dấu **I understand that nothing can be brought back** (Tôi hiểu rằng không thể khôi phục gì cả) rồi nhấn **Delete everything and close the app** (Xóa mọi thứ và đóng ứng dụng). Không thể khôi phục chúng sau đó.
5. Bạn đã bật Telegram ở đây? Trong Telegram, chọn **Settings → Advanced → Connection type** và **Disable proxy**.
6. Thoát ứng dụng rồi xóa chương trình.
   - **Windows:** mở **Cài đặt → Ứng dụng → Ứng dụng đã cài đặt**, tìm **Proxy Workbench** rồi nhấn **Gỡ cài đặt**. Bạn dùng bản portable? Hãy xóa thư mục của nó.
   - **Mac:** trong **Ứng dụng**, kéo **Proxy Workbench** vào **Thùng rác**.
   - **Linux:** xóa tệp AppImage.

Ứng dụng từng thiết lập máy chủ cho bạn? Trước bước 1, nhấn **Remove from the server** (Gỡ khỏi máy chủ) như [hướng dẫn tại đây](own-server.vi.md#nếu-không-hoạt-động). Sau đó ngừng thuê trên trang web hosting, nếu không bạn sẽ tiếp tục bị tính tiền.

## Trên điện thoại

- **Android:** mở Workbench VPN rồi chạm **Ngắt kết nối**. Sau đó gỡ nó như mọi ứng dụng khác.
- **iPhone:** xóa ứng dụng tải từ App Store. Bạn dùng cách không cần ứng dụng? Mở **Cài đặt → Wi-Fi**, chạm chữ “i” bên cạnh mạng của bạn, rồi chọn **Định cấu hình proxy** và **Tắt**.

## Nếu không hoạt động

- **Mất Internet.** Cài lại ứng dụng, mở lên và để nó [trả lại cài đặt](it-does-not-work.vi.md#internet-mất-hoàn-toàn). Sau đó gỡ bỏ lần nữa.
- **Bạn đã xóa chương trình trước đó rồi.** Hãy cài lại, làm từ bước 1 đến bước 3 rồi gỡ lần nữa.
- **Telegram không kết nối được.** Proxy của nó vẫn đang bật: hãy làm bước 5.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
