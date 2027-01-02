---
layout: guide
lang: vi
title: "Trang web hoặc ứng dụng nhắn tin không mở được"
description: "Nhập địa chỉ, tìm nguyên nhân gây cản trở và nhận một nút bấm có thể giúp ích."
entrance: both
order: 2
---

# Trang web hoặc ứng dụng nhắn tin không mở được

[English](site-does-not-open.md)

Nhập địa chỉ trang web. Ứng dụng sẽ tìm ra thứ đang gây cản trở và gợi ý một nút bấm có thể giúp ích.

**Nút cần dùng: Tìm hiểu vì sao trang web không mở được**

## Cần làm gì

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download). Trên điện thoại Android, mở [Workbench VPN](phone-android.vi.md), chạm **Thêm**, rồi **Trang web không mở được?** Nhập trang web và chạm **Kiểm tra**: ứng dụng sẽ cho biết cần làm gì.
2. Nhấn **Tất cả cách và cài đặt**, rồi nhấn **Tìm hiểu vì sao trang web không mở được**.
3. Nhập trang web, ví dụ `example.org`. Với ứng dụng nhắn tin, hãy nhập địa chỉ web của nó: `whatsapp.com`, `signal.org` hoặc `discord.com`. Telegram có [nút riêng](telegram.vi.md).
4. Nhấn **Tìm hiểu**. Chờ một chút, bạn sẽ thấy lý do bằng lời dễ hiểu, ví dụ **Mạng của bạn chặn trang web này**.
5. Nhấn nút màu xanh lá lớn bên dưới, ví dụ **Mở qua máy chủ**.
6. Tải lại trang web đó.

<img src="../assets/screenshots/open/why-result.webp" alt="Lý do trang web không mở được và nút màu xanh lá có thể giúp ích" width="440">

## Bạn có thể thấy nút nào

- **Mở qua máy chủ**. Trang web bị chặn tại đây. Ứng dụng sẽ kết nối và mở trang web.
- **Mở trang web không cần máy chủ**, dưới mục **Cách khác**. Ứng dụng tìm cách vượt chặn miễn phí mà không qua máy chủ trung gian. Khi đó trang web vẫn thấy địa chỉ thật của bạn.
- **Đổi địa chỉ IP**, hoặc **Cách không cần máy chủ riêng** nếu bạn không có máy chủ. Mạng không có vấn đề. Chính trang web từ chối bạn, và một địa chỉ khác có thể giúp ích.

**Điều cần biết.** Để kiểm tra trang web, ứng dụng gửi yêu cầu từ máy tính của bạn, nên mạng của bạn nhìn thấy yêu cầu này giống như mọi lượt truy cập thông thường.

## Nếu không hoạt động

- **“Trang web mở được từ đây.”** Mạng của bạn không chặn trang này. Hãy tải lại trang hoặc tắt tiện ích mở rộng trên trình duyệt.
- **Trang web mở được nhưng ứng dụng nhắn tin thì không.** Ứng dụng nhắn tin còn dùng thêm các địa chỉ khác. Nhấn [**Kết nối**](connect.vi.md).
- **“Đây chỉ là phỏng đoán.”** Một vài lượt kiểm tra không nhận được phản hồi. Đợi một phút rồi nhấn **Tìm hiểu** lại.
- **Chỉ mở được vài trang web, chẳng hạn ngân hàng.** Xem [Chỉ mở được các trang web được duyệt](allowed-sites-only.vi.md).
- **Dịch vụ AI từ chối bạn.** Xem [ChatGPT và các dịch vụ AI khác](ai-services.vi.md).
- **Vấn đề khác.** Xem [Không hoạt động: giờ phải làm gì](it-does-not-work.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
