---
layout: guide
lang: vi
title: "Tiện ích VPN miễn phí cho Chrome, Edge và Firefox"
description: "Cài tiện ích trình duyệt mã nguồn mở cho Chrome, Edge, Brave, Opera hoặc Firefox mà không cần cài phần mềm máy tính hay quyền quản trị."
entrance: open
order: 66
---

# Tiện ích VPN miễn phí cho Chrome, Edge và Firefox

[English](free-vpn-browser.md)

Tiện ích trình duyệt Proxy Workbench chỉ chuyển lưu lượng của trình duyệt này qua proxy miễn phí đã kiểm tra, proxy riêng của bạn hoặc cổng cục bộ. Tiện ích miễn phí, mã nguồn mở, không cần tài khoản và hoạt động mà không cần cài phần mềm máy tính hay quyền quản trị viên.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.vi.html">Tải Proxy Workbench</a></p>

## Cách cài tiện ích trình duyệt

1. Tải tệp nén ZIP cho trình duyệt của bạn từ [hướng dẫn tiện ích](extension.vi.md#tải-tệp-nén) (Chrome/Edge/Brave/Opera/Vivaldi/Yandex, hoặc Firefox 109+) rồi giải nén vào một thư mục cố định.
2. **Chrome, Edge, Brave, Opera:** mở `chrome://extensions` (hoặc `edge://extensions`, `brave://extensions`, `opera://extensions`), bật **Chế độ nhà phát triển** (Developer mode), nhấp **Tải tiện ích đã giải nén** (Load unpacked) rồi chọn thư mục chứa `manifest.json`.
3. **Firefox:** mở `about:debugging#/runtime/this-firefox`, nhấp **Load Temporary Add-on** (Tải tiện ích tạm thời) rồi chọn `manifest.json` (Firefox gỡ tiện ích tạm thời khi đóng trình duyệt, nên cần nạp lại sau khi khởi động lại).
4. Nhấp biểu tượng tiện ích, chọn **Miễn phí, đã kiểm tra** (hoặc **Proxy của tôi** / **Cổng**), chọn **Quốc gia** rồi nhấn **Kết nối**.
5. Đọc cảnh báo proxy miễn phí một lần, đợi cho đến khi biểu tượng hiện **ON**, và nhấn **Ngắt kết nối** khi dùng xong.

Proxy miễn phí thuộc về người lạ và chỉ truyền `https://` và `wss://` (trang `http://` thường bị chặn trên các trang đã chọn). Đừng bao giờ nhập mật khẩu hoặc mở ngân hàng qua đó ([Có an toàn không?](is-it-safe.vi.md)). Bạn cũng có thể chọn **Chỉ trang này**, **Chỉ thẻ này** (Firefox), **Chỉ trang web trong danh sách**, **Không dùng proxy** và **Giới hạn WebRTC khi kết nối** ([hướng dẫn đầy đủ](extension.vi.md)).

## Tiện ích trình duyệt có bảo vệ các chương trình khác trên máy tính không?

Không. Tiện ích trình duyệt chỉ là proxy cho riêng trình duyệt đó, không phải VPN cho toàn bộ thiết bị. Các trình duyệt khác và ứng dụng máy tính vẫn đi trực tiếp. Để bảo vệ cả máy tính, hãy cài ứng dụng máy tính ([hướng dẫn Kết nối](connect.vi.md), [Toàn bộ máy tính](whole-computer.vi.md)).

## Vì sao tiện ích chưa có trên Chrome Web Store hoặc Firefox Add-ons?

Tiện ích chưa được đăng lên cửa hàng trình duyệt, nên bạn cần nạp thủ công từ tệp nén ZIP chính thức. Bản cập nhật không tự động đến: hãy tải tệp nén mới, thay các tệp trong cùng thư mục rồi tải lại thẻ tiện ích.

## Safari trên máy Mac thì sao?

Không tệp nén nào chạy được trong Safari vì Safari cần tiện ích gốc riêng và chữ ký Apple. Thay vào đó, hãy cài ứng dụng máy tính cho Mac; Safari sẽ tự động dùng proxy hệ thống của ứng dụng ([hướng dẫn Safari trên Mac](safari-mac.vi.md)).

## Nếu không hoạt động

- **Không bật được Chế độ nhà phát triển.** Chính sách công ty hoặc trường học chặn tiện ích thủ công trên trình duyệt này.
- **Không tìm thấy proxy hoạt động sau 12 lần thử.** Chọn quốc gia khác, nhấp **Tải lại danh sách**, hoặc thử lại sau.
- **Ngân hàng hoặc trang nội bộ bị lỗi.** Thêm tên miền của trang vào **Không dùng proxy** rồi nhấp **Lưu**.
- **GitHub và các máy chủ dự phòng bị chặn.** Thay vào đó, hãy dùng chế độ **Proxy của tôi** hoặc **Cổng** cục bộ.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
