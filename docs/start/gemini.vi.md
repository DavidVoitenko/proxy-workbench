---
layout: guide
lang: vi
title: "Gemini không dùng được ngay cả khi bật VPN"
description: "Kiểm tra từng bước địa chỉ máy chủ, cookie trình duyệt và quốc gia tài khoản Google."
entrance: open
order: 28
---

# Gemini không dùng được ngay cả khi bật VPN

[English](gemini.md)

Google Gemini báo không hỗ trợ tại quốc gia của bạn hoặc từ chối mở ngay cả khi VPN đã kết nối.

## Các bước kiểm tra

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Trên máy tính, mở **All ways and settings** (Tất cả cách và cài đặt), sau đó mở **For AI services: ChatGPT, Claude, Gemini** (Dành cho dịch vụ AI: ChatGPT, Claude, Gemini), đánh dấu Gemini rồi nhấn **Find a way and connect** (Tìm cách và kết nối) ([ChatGPT và các dịch vụ AI khác](ai-services.vi.md)). Trên Android, mở **Thêm** → **Dành cho dịch vụ AI** rồi chọn Gemini.
2. Kiểm tra quốc gia mà các trang web nhìn thấy trên [trang kiểm tra kết nối](https://proxyworkbench.com/vpn-check.vi.html) rồi đối chiếu với [danh sách quốc gia Gemini hỗ trợ của Google](https://support.google.com/gemini/answer/13594961).
3. Mở `gemini.google.com` trong cửa sổ ẩn danh mới để thử mà không có cookie đã lưu.
4. Kiểm tra quốc gia tài khoản Google, yêu cầu độ tuổi và hồ sơ thanh toán. Google kiểm tra quốc gia gắn với tài khoản cùng các quy định công việc, trường học hoặc Family Link, không chỉ dựa vào địa chỉ IP. Nếu bạn đã chuyển chỗ ở lâu dài và quốc gia hiển thị bị sai, xem [biểu mẫu thay đổi quốc gia tài khoản của Google](https://policies.google.com/country-association-form).
5. Nếu bạn dùng ứng dụng Gemini trên điện thoại, lưu ý danh sách quốc gia hỗ trợ có thể khác với bản web và còn phụ thuộc vào quốc gia Google Play của bạn.

Máy chủ công khai miễn phí thường bị Google chặn hoặc yêu cầu xác minh. Đừng nhập mật khẩu Google qua máy chủ do người lạ vận hành ([Mức độ an toàn ra sao?](is-it-safe.vi.md)); để đăng nhập thường xuyên, hãy dùng [máy chủ riêng của bạn](own-server.vi.md) hoặc [proxy riêng của bạn](own-proxy.vi.md).

## Nếu không hoạt động

- Máy chủ bị từ chối. Thử **Another server** (Máy chủ khác) hoặc chọn quốc gia khác trong **For AI services** (Dành cho dịch vụ AI) (trên Android: **Dành cho dịch vụ AI**).
- Tài khoản công việc, trường học hoặc do tổ chức quản lý. Quản trị viên có thể tắt Gemini bất kể bạn ở đâu hay có bật VPN hay không.
- Google yêu cầu xác nhận bạn là người thật. Hãy tự hoàn thành bước kiểm tra trong trình duyệt. Proxy Workbench không bao giờ giải thay bạn.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
