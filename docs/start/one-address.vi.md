---
layout: guide
lang: vi
title: "Một địa chỉ cho chương trình của tôi"
description: "Nhập một địa chỉ vào chương trình của bạn, ứng dụng sẽ tự đổi các proxy phía sau."
entrance: proxies
order: 22
---

# Một địa chỉ cho chương trình của tôi

[English](one-address.md)

Trang này dành cho chương trình có cài đặt proxy riêng. Để mở trang web trong trình duyệt thì [nhấn một nút](connect.vi.md) dễ hơn. Proxy Workbench cấp cho bạn một địa chỉ. Bạn chỉ nhập một lần: mỗi kết nối mới sẽ đi qua proxy hoạt động tiếp theo và bỏ qua những proxy bị lỗi.

Trước tiên hãy [tìm proxy miễn phí](find-free-proxies.vi.md) hoặc [kiểm tra danh sách riêng của bạn](check-my-list.vi.md): ứng dụng cần ít nhất một proxy đang hoạt động.

**Nút cần nhấn: Copy (Sao chép)**

## Cần làm gì

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Gateway** (Cổng kết nối) ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download). Ở phía trên bạn thấy **On** (Bật), bên dưới là một địa chỉ, thường là `127.0.0.1:8899`.
2. Hiện chữ **Off** (Tắt)? Hãy bật công tắc bên cạnh.
3. Nhấn **Copy** (Sao chép) bên cạnh địa chỉ.
4. Mở cài đặt proxy trong chương trình của bạn và chọn loại **SOCKS5** hoặc **HTTP**. Thường loại nào cũng được.
5. Chương trình của bạn chỉ có một ô cho tất cả? Dán nội dung vừa sao chép ở bước 3: tên đăng nhập và mật khẩu đã nằm sẵn trong đó. Có nhiều ô? Nhập địa chỉ `127.0.0.1` và cổng `8899`, hoặc đúng giá trị ứng dụng hiển thị, rồi sao chép tên đăng nhập và mật khẩu từ cùng trang đó. Thiếu chúng thì địa chỉ không hoạt động.
6. Trong chương trình đó, mở bất kỳ trang nào hiển thị địa chỉ IP của bạn. Địa chỉ đó phải khác địa chỉ thật của bạn.

![Trang hiển thị địa chỉ cho các chương trình của bạn](../assets/screenshots/open/gateway.webp)

Hãy giữ Proxy Workbench chạy trong lúc chương trình của bạn hoạt động. Bạn có thể đóng trang của nó trong trình duyệt. Địa chỉ này chỉ mở cho riêng máy tính này. Mật khẩu vẫn giữ nguyên sau khi khởi động lại nên bạn chỉ cần nhập một lần. Có người khác biết mật khẩu? Nhấn **New password** (Mật khẩu mới) bên cạnh, rồi nhập mật khẩu mới vào chương trình của bạn.

**Điều cần biết.** Người lạ vận hành các proxy miễn phí. Đừng đặt địa chỉ này vào trình duyệt dùng hằng ngày và đừng bao giờ mở email hay ngân hàng qua đó.

## Khi bạn cần thêm

- **Đổi địa chỉ khác khi gặp lỗi, sau vài phút hoặc ngay khi bạn yêu cầu.** Xem [Tự động đổi đầu ra](../gateway/exit-rotation.md).
- **Giữ cùng một địa chỉ trong một thời gian.** Thêm tên phiên vào tên đăng nhập. Xem [sổ tay hướng dẫn](../program/manual.en.md#gateway).
- **Một cổng riêng cho từng quốc gia hoặc công việc.** Xem [Cổng nhóm](../gateway/group-ports.md).
- **Dùng thêm proxy riêng và proxy trả phí.** Thêm chúng trong [Proxy cá nhân của tôi](../proxies/personal.md) và bật [trong cùng phần cài đặt đó](../gateway/exit-rotation.md).

## Nếu không hoạt động

- **“Proxies in pool” (Proxy trong nhóm) hiện số 0.** Bạn thấy dòng này dưới mục **More settings** (Thêm cài đặt). Lúc này chưa có proxy nào hoạt động: hãy tìm hoặc kiểm tra lại.
- **Chương trình hoàn toàn không kết nối được.** So sánh địa chỉ, cổng, tên đăng nhập và mật khẩu với thông tin trong ứng dụng, rồi xem **Gateway** (Cổng kết nối) đã bật chưa. Hãy thử loại còn lại, HTTP hoặc SOCKS5.
- **Một số trang mở được còn trang khác thì không.** Proxy mở được trang này có thể bị trang khác chặn. Hãy kiểm tra proxy ngay với trang web bạn cần.
- **Chương trình của bạn là một script.** Xem các ví dụ có sẵn cho [nhiều ngôn ngữ](../automation/clients-other-languages.md) hoặc [kết nối với API](api-mcp-n8n.vi.md).
- **Tên các mục bên trái khác đi.** **Advanced mode** (Chế độ nâng cao) đang bật. Nhấn vào đó ở phía trên để quay về giao diện đơn giản như hướng dẫn này.
- **Bạn muốn quay lại như cũ.** Tắt proxy trong cài đặt chương trình của bạn.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
