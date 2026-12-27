---
layout: guide
lang: vi
title: "Proxy cho Janitor AI: địa chỉ mô hình, không phải proxy mạng"
description: "Vì sao proxy dạng IP:port không dùng được trong mục Proxy của Janitor AI và cần nhập gì thay thế."
entrance: open
order: 6.5
---

# Proxy cho Janitor AI: địa chỉ mô hình, không phải proxy mạng

[English](janitor-ai-proxy.md)

Bạn tìm “proxy cho Janitor AI” và nhận được các địa chỉ `IP:port`, hoặc dán địa chỉ `127.0.0.1` của Proxy Workbench vào mục **Proxy** trong Janitor AI và gặp lỗi.

Trong Janitor AI (**API Settings → Proxy**), từ **Proxy** có nghĩa là **địa chỉ API mô hình AI tương thích với OpenAI** (một URL `https://` của dịch vụ mô hình như OpenRouter), chứ không phải proxy mạng HTTP hay SOCKS5.

1. Tách riêng kết nối mạng và URL mô hình. Nếu chính trang web Janitor AI không mở được trên mạng của bạn, hãy kết nối trình duyệt bằng [một nút](connect.vi.md) trong Proxy Workbench trước. **Không** dán `127.0.0.1` hoặc proxy mạng vào cài đặt Janitor AI.
2. Chọn một nhà cung cấp mô hình AI chính thức có API chat completions tương thích với OpenAI (ví dụ [OpenRouter](https://openrouter.ai/) hoặc dịch vụ khác bạn tin tưởng) rồi tạo khóa API trong tài khoản của bạn. Giữ kín khóa này.
3. Sao chép chính xác **Model Name** (ID mô hình) từ danh sách mô hình của nhà cung cấp, không sửa dù chỉ một ký tự.
4. Trong cuộc trò chuyện Janitor AI, mở menu → **API Settings → Proxy**, thêm một cấu hình và điền:
   - **Model Name**: ID mô hình chính xác ở bước 3.
   - **Proxy URL** (API URL): địa chỉ chat completions của nhà cung cấp (với OpenRouter là `https://openrouter.ai/api/v1/chat/completions`, không thêm gì phía sau).
   - **API Key**: khóa API của bạn từ bước 2.
5. Nhấn **Save Settings** và **tải lại thẻ trình duyệt** (`F5`). Nếu không tải lại, Janitor AI có thể bỏ qua cài đặt mới.

## Nếu không hoạt động

- **Lỗi `401` hoặc `403`.** Dán lại khóa API không kèm dấu cách thừa và kiểm tra khóa còn hoạt động trong tài khoản nhà cung cấp.
- **Lỗi `404` hoặc không tìm thấy mô hình.** Đảm bảo URL kết thúc bằng `/chat/completions` (với OpenRouter) và ID mô hình khớp chính xác với trang nhà cung cấp.
- **Lỗi `429` (giới hạn tốc độ).** Gói mô hình miễn phí có giới hạn lượt gửi rất chặt; chờ một lúc hoặc chọn ID mô hình khác.
- **Chính trang Janitor AI không mở được.** Xem [ChatGPT và các dịch vụ AI khác](ai-services.vi.md) hoặc [Một trang web hoặc ứng dụng nhắn tin không mở được](site-does-not-open.vi.md). Đừng bao giờ gửi khóa API trả phí qua proxy miễn phí không đáng tin cậy ([Có an toàn không?](is-it-safe.vi.md)).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
