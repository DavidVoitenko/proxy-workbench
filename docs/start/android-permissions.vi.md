---
layout: guide
lang: vi
title: "Workbench VPN cần những quyền gì trên Android?"
description: "Xem vì sao Android hỏi quyền truy cập VPN, máy ảnh, thông báo và cập nhật."
entrance: open
order: 2.1
---

# Workbench VPN cần những quyền gì trên Android?

[English](android-permissions.md)

Điện thoại báo ứng dụng có thể theo dõi lưu lượng mạng, và bạn cần quyết định có cho phép hay không.

1. Kiểm tra xem hộp thoại có hiện ra ngay sau khi bạn chạm **Kết nối** trong [Workbench VPN](phone-android.vi.md) không. Hãy hủy nếu bạn không tự bấm kết nối.
2. Quyết định xem bạn tin tưởng ai cho kết nối này. Quyền VPN cho phép ứng dụng định tuyến lưu lượng mạng. Người vận hành máy chủ có thể thấy bạn mở những trang web nào. [Ai thấy những gì](is-it-safe.vi.md)
3. Đối chiếu các yêu cầu quyền khác với danh sách bên dưới. Xem lại quyền trong cài đặt điện thoại theo [hướng dẫn của Android](https://support.google.com/android/answer/9431959).

## Các quyền dùng để làm gì

| Quyền | Mục đích |
| --- | --- |
| Internet và trạng thái mạng | Kết nối tới máy chủ và phát hiện thay đổi mạng. |
| Dịch vụ chạy nền (foreground service) và loại riêng cho VPN | Giữ kết nối chạy khi bạn thoát khỏi ứng dụng. |
| Thông báo | Hiển thị trạng thái kết nối và các nút điều khiển VPN. |
| Tự khởi động sau khi khởi động lại máy | Kiểm tra trạng thái VPN trước đó để kết nối lại hoặc báo cho bạn biết VPN đang tắt. |
| Máy ảnh | Quét mã QR khi bạn yêu cầu. Bạn có thể dán liên kết thay thế. |
| Sinh trắc học | Yêu cầu hệ thống xác minh nếu bạn bật khóa ứng dụng. |
| Cài đặt gói và cập nhật không hỏi lại | Chuyển bản cập nhật đã kiểm tra của chính Workbench VPN cho Android. Android có thể tự cài nếu được phép. |

Để bạn chọn ứng dụng nào dùng VPN, ứng dụng hỏi Android xem máy có những ứng dụng nào. Tên các ứng dụng đó chỉ nằm trên điện thoại của bạn. Danh sách quyền trong [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) không có micrô, danh bạ, tin nhắn, vị trí hay quyền truy cập toàn bộ tệp. Khi bạn chọn mở một tệp, ứng dụng chỉ có quyền truy cập tệp đó. Xem [Quyền riêng tư](../privacy.md) để biết ứng dụng lưu và kết nối những gì.

## Nếu thấy yêu cầu lạ

Hãy hủy và [kiểm tra nguồn gốc ứng dụng](phone-android.vi.md). Đừng cấp thêm quyền theo yêu cầu của người lạ trên chat. Khi cần hỗ trợ, chỉ gửi nội dung chữ của hộp thoại, không kèm mã hay thông tin cá nhân.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
