---
layout: guide
lang: vi
title: "ChatGPT và các dịch vụ AI khác không mở được"
description: "Chọn các dịch vụ bạn cần. Ứng dụng sẽ tìm cách thực sự truy cập được và kết nối."
entrance: open
order: 6
---

# ChatGPT và các dịch vụ AI khác không mở được

[English](ai-services.md)

Một dịch vụ AI vẫn có thể mở trang chủ nhưng lại từ chối quốc gia hoặc địa chỉ của bạn. Ứng dụng kiểm tra từng dịch vụ theo quy tắc riêng của nó, nên trang báo “không hỗ trợ tại quốc gia của bạn” không được tính là mở được. Ứng dụng hỗ trợ ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney và Mistral.

**Nút cần nhấn: Find a way and connect** (Tìm cách và kết nối)

## Trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt), sau đó nhấn **For AI services: ChatGPT, Claude, Gemini** (Dành cho dịch vụ AI: ChatGPT, Claude, Gemini).
3. Chỉ chọn những dịch vụ bạn cần rồi nhấn **Check from here** (Kiểm tra từ đây). Nếu tất cả đều báo **works** (hoạt động), vấn đề không phải do mạng.
4. Nhấn **Find a way and connect** (Tìm cách và kết nối). Ứng dụng thử máy chủ của riêng bạn trước và sẽ hỏi trước khi dùng máy chủ của người lạ.
5. Chờ thấy **You are connected** (Đã kết nối) hoặc **On, without a server** (Đang bật, không dùng máy chủ), sau đó mở dịch vụ và đăng nhập như bình thường.

Sau khi bạn đồng ý dùng máy chủ công khai, ứng dụng cũng đọc tệp `opens.json` bên cạnh danh sách máy chủ (tối đa một lần mỗi ba giờ, bỏ qua nếu cũ hơn 24 giờ). Dưới ChatGPT, Claude, Gemini và Copilot, ứng dụng cho biết có bao nhiêu quốc gia mở được, ví dụ **Opens in 53 of 55 countries** (Mở được ở 53/55 quốc gia). Khi quốc gia bạn chọn từ chối một dịch vụ, ứng dụng gợi ý các quốc gia khác và có nút để chuyển nhanh. Khi tìm kiếm, ứng dụng thử các quốc gia mở được tất cả dịch vụ đã chọn trước, tiếp theo là chưa rõ, và cuối cùng là bị từ chối. Mọi máy chủ vẫn được kiểm tra trước khi dùng, và quốc gia bạn chọn luôn được ưu tiên.

<img src="../assets/screenshots/open/ai-services.webp" alt="Danh sách các dịch vụ AI kèm kết quả kiểm tra" width="440">

## Trên điện thoại Android

1. Trong [Workbench VPN](phone-android.vi.md), chạm **Thêm**, sau đó chạm **Dành cho dịch vụ AI**.
2. Chọn các dịch vụ bạn cần. Ứng dụng tìm máy chủ truy cập được tất cả các dịch vụ đó và kết nối.

## Ý nghĩa các kết quả

- **Hoạt động.** Dịch vụ cho phép địa chỉ này truy cập. Ứng dụng không đăng nhập nên không biết các giới hạn trong tài khoản của bạn.
- **Không khả dụng ở quốc gia của địa chỉ này.** Bạn cần máy chủ ở một quốc gia khác.
- **Từ chối địa chỉ này.** Quốc gia phù hợp nhưng dịch vụ đã chặn đúng địa chỉ này. Địa chỉ khác có thể hoạt động.
- **Bản thân dịch vụ đang gặp sự cố.** Hãy chờ rồi thử lại.
- **Chưa rõ.** Mở dịch vụ trên trình duyệt để xem.

**Điều cần biết.** Một quốc gia khác không làm thay đổi điều khoản dịch vụ, và dịch vụ vẫn có thể giới hạn tài khoản. OpenAI và Anthropic công bố danh sách quốc gia của họ: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Nếu không hoạt động

- **“These sites did not open through anything the app has.”** (Các trang này không mở được qua bất kỳ cách nào ứng dụng có.) Hãy chọn ít dịch vụ hơn rồi thử lại. Thông báo sẽ nêu tên dịch vụ bị từ chối.
- **Ứng dụng báo “hoạt động”, nhưng trình duyệt hỏi bạn có phải con người không.** Hãy tự xác nhận trên trình duyệt. Ứng dụng không bao giờ làm thay bạn.
- **Trước đó dùng được rồi ngừng.** Dịch vụ đã chặn địa chỉ đó. Nhấn **Find a way and connect** (Tìm cách và kết nối) lần nữa.
- **Thường xuyên xảy ra.** Các dịch vụ này chặn nhiều địa chỉ miễn phí. [Proxy riêng của bạn](own-proxy.vi.md) ổn định hơn và giữ nguyên một địa chỉ.
- **Bạn thích dùng cửa sổ lệnh (terminal).** Với gói Python, lệnh `proxy-workbench unblock check` kiểm tra từ máy của bạn (và hiển thị số quốc gia cùng gợi ý tương tự khi có tệp `opens.json` mới), còn `proxy-workbench unblock up --auto --for chatgpt --system-proxy` tìm cách và kết nối trình duyệt. Cho tất cả dịch vụ, hãy ghi `ai`. Với bộ cài Windows, tên lệnh là `proxy-workbench-cli`.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
