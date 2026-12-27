---
layout: guide
lang: vi
title: "Dùng Safari trên Mac qua Proxy Workbench"
description: "Đưa Safari qua Proxy Workbench bằng cài đặt proxy hệ thống của macOS, không cần tiện ích mở rộng."
entrance: open
order: 41
---

# Dùng Safari trên Mac qua Proxy Workbench

[English](safari-mac.md)

Bạn duyệt web bằng Safari trên Mac và muốn đưa lưu lượng qua Proxy Workbench, vì tiện ích mở rộng của chúng tôi hỗ trợ Chrome và Firefox chứ không hỗ trợ Safari.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench trên Mac, chọn **Internet** ở bên trái rồi nhấn **Connect** (Kết nối).
2. Chờ hiện **You are connected** (Đã kết nối) hoặc **On, without a server** (Đang bật, không dùng máy chủ). Ở chế độ mặc định **Browser and most programs** (Trình duyệt và hầu hết chương trình), Proxy Workbench đặt proxy HTTP và HTTPS của macOS cho kết nối mạng đang dùng, và Safari tự động sử dụng proxy đó ([cài đặt proxy của Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Nếu macOS hỏi mật khẩu quản trị viên để thay đổi cài đặt proxy mạng, hãy xác nhận trong cửa sổ hệ thống.
4. Mở Safari và kiểm tra địa chỉ mà các trang web nhìn thấy ([Kiểm tra tốc độ và địa chỉ](check-connection.vi.md)). Khi ứng dụng hiện **On, without a server** (Đang bật, không dùng máy chủ), các trang web vẫn thấy địa chỉ thật của bạn.
5. Khi dùng xong, nhấn **Disconnect** (Ngắt kết nối) trong ứng dụng hoặc từ thanh menu của Mac cạnh đồng hồ. Proxy Workbench sẽ khôi phục cài đặt proxy trước đó của macOS.

Không nhập mật khẩu hoặc mở ngân hàng qua máy chủ miễn phí của người lạ ([Có an toàn không?](is-it-safe.vi.md)).

## Nếu không hoạt động

- **Safari bỏ qua proxy hoặc vẫn hiện quốc gia cũ.** Kiểm tra [Chuyển tiếp bảo mật iCloud](https://support.apple.com/en-us/102602) trong **Cài đặt hệ thống → Tài khoản Apple → iCloud → Chuyển tiếp bảo mật** và tạm dừng tính năng này khi dùng Proxy Workbench, hoặc bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md).
- **Bạn muốn kiểm tra macOS đã áp dụng gì.** Trong Safari, mở **Safari → Cài đặt → Nâng cao → Proxy → Thay đổi cài đặt** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Đang bật một VPN khác.** Hãy tắt VPN đó hoặc làm theo hướng dẫn [Giữ VPN khác bật khi duyệt web](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **Mất Internet sau khi ứng dụng bị thoát đột ngột.** Mở lại Proxy Workbench để ứng dụng khôi phục cài đặt, hoặc xem [Sửa lỗi Internet sau khi dùng VPN](fix-internet.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
