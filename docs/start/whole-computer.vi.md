---
layout: guide
lang: vi
title: "Chọn những gì đi qua VPN"
description: "Toàn bộ máy tính hay chỉ trình duyệt, mọi trang web hay chỉ một số trang."
entrance: open
order: 8
---

# Chọn những gì đi qua VPN

[English](whole-computer.md)

Lúc mới bật, VPN phục vụ trình duyệt và hầu hết chương trình. Một số chương trình bỏ qua VPN và vào mạng như bình thường. Một công tắc sẽ đưa mọi chương trình đi qua VPN.

**Công tắc cần dùng: Toàn bộ máy tính**

## Toàn bộ máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **Connect** (Kết nối) và chờ dòng **You are connected** (Đã kết nối).
3. Nhấn **All ways and settings** (Tất cả cách và cài đặt) rồi bật **Entire computer** (Toàn bộ máy tính). Bạn thấy **On, without a server** (Đang bật, không dùng máy chủ) và không thấy công tắc này? Ứng dụng hiện đang chạy không qua máy chủ. Nhấn **Connect through a server** (Kết nối qua máy chủ), sau đó bật **Entire computer** (Toàn bộ máy tính). Để luôn đi qua máy chủ mọi lúc, chọn **All ways and settings → Choose which sites go through the connection** (Tất cả cách và cài đặt → Chọn trang web đi qua kết nối), đánh dấu **Always hide my address** (Luôn ẩn địa chỉ của tôi), nhấn **Save** (Lưu) rồi kết nối lại.
4. Hệ thống sẽ xin quyền. Nhập mật khẩu trên Mac hoặc Linux, hoặc nhấn **Yes** trên Windows. Cửa sổ đó thuộc về hệ thống và ứng dụng không thấy mật khẩu.
5. Chờ dòng **All browsers and apps** (Tất cả trình duyệt và ứng dụng) hiện bên dưới công tắc.

![Trang All ways and settings với công tắc Entire computer và dòng chữ All browsers and apps](../assets/screenshots/open/whole-computer.webp)

Khi công tắc đang bật, ứng dụng chỉ dùng các cách đi qua máy chủ. Tắt công tắc đi, VPN sẽ chỉ phục vụ trình duyệt và hầu hết chương trình như cũ. Không có gì được cài cố định vào hệ thống, nên ứng dụng sẽ hỏi lại quyền sau khi bạn khởi động lại.

## Chỉ một số trang web

1. Nhấn **All ways and settings** (Tất cả cách và cài đặt), sau đó nhấn **Choose which sites go through the connection** (Chọn trang web đi qua kết nối).
2. Chọn một trong ba tùy chọn:
   - **Everything.** (Tất cả.)
   - **Only sites from my list.** (Chỉ các trang trong danh sách của tôi.) Mọi trang khác mở trực tiếp như khi không dùng VPN.
   - **Everything except.** (Tất cả ngoại trừ.) Hữu ích cho ngân hàng và các trang từ chối VPN.
3. Nhập các trang web, mỗi dòng một trang.
4. Nhấn **Save** (Lưu).

Các trang mở trực tiếp luôn thấy địa chỉ thật của bạn.

## Chỉ một số chương trình

Trên Windows và Linux, bạn có thể chọn cách hoạt động của danh sách chương trình:

1. Nhấn **All ways and settings** (Tất cả cách và cài đặt), sau đó nhấn **Choose which sites go through the connection** (Chọn trang web đi qua kết nối).
2. Trong mục **Programs** (Chương trình), chọn một trong hai:
   - **These programs without the VPN.** (Các chương trình này không qua VPN.) Chúng đi trực tiếp, còn mọi thứ khác đi qua VPN.
   - **Only these programs through the VPN.** (Chỉ các chương trình này qua VPN.) Mọi thứ khác đi trực tiếp, kể cả DNS của chúng.
3. Thêm chương trình bằng nút **Choose a program** (Chọn chương trình). Nếu một chương trình mở thêm chương trình khác, như trình khởi chạy trò chơi hay tệp hỗ trợ, hãy thêm luôn tệp đó.
4. Với mục **Only these programs through the VPN** (Chỉ các chương trình này qua VPN), hãy bật thêm **Whole computer, every program (VPN)** (Toàn bộ máy tính, mọi chương trình (VPN)) rồi nhấn **Save** (Lưu). Proxy hệ thống không phân biệt được từng chương trình.

Khi bật **Only these programs through the VPN** (Chỉ các chương trình này qua VPN) mà không có máy chủ nào phản hồi, chỉ các chương trình trong danh sách bị mất kết nối. Hãy giữ dấu tick ở **Stay offline if the connection drops** (Ngắt mạng nếu mất kết nối) để chúng cũng không đi trực tiếp khi VPN khởi động lại. Trình duyệt được trỏ thủ công vào cổng cục bộ của ứng dụng cũng dùng VPN ở chế độ này. Nếu danh sách trống, nút **Connect** (Kết nối) sẽ bị khóa cho đến khi bạn thêm một chương trình.

Trên macOS, hệ thống không báo đáng tin cậy cho ứng dụng biết chương trình nào mở kết nối, nên lựa chọn này bị ẩn ở đó. Hãy dùng danh sách trang web ở trên thay thế.

Trong dòng lệnh, truyền `--device` và một hoặc nhiều đường dẫn `--only-app`:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## Nếu VPN bị ngắt

Để các trang web không thấy địa chỉ thật của bạn khi VPN bị ngắt, hãy mở **All ways and settings → Choose which sites go through the connection** (Tất cả cách và cài đặt → Chọn trang web đi qua kết nối), đánh dấu **Stay offline if the connection drops** (Ngắt mạng nếu mất kết nối) rồi nhấn **Save** (Lưu). Các trang trong trình duyệt sẽ chờ cho đến khi VPN hoạt động lại. Các chương trình bỏ qua VPN vẫn đi ngoài VPN: với chúng hãy bật thêm **Entire computer** (Toàn bộ máy tính). Thoát ứng dụng hoặc nhấn **Disconnect** (Ngắt kết nối) sẽ tắt chế độ bảo vệ này.

## Nếu không hoạt động

- **Bạn đã đóng cửa sổ của hệ thống.** Bật lại công tắc và đồng ý.
- **Bạn dùng máy tính của công ty hoặc trường học.** Máy có thể không cho phép. Hãy để tắt công tắc: trình duyệt vẫn hoạt động mà không cần nó.
- **Có một VPN khác đang bật.** Hãy tắt VPN đó trước.
- **Linux không hiện công tắc.** Máy tính cần `pkexec`. Cài gói `polkit` (trên một số hệ thống là `pkexec`) rồi mở lại ứng dụng.
- **Một trang web không chịu mở.** Thêm trang đó vào **Everything except** (Tất cả ngoại trừ).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
