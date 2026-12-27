---
layout: guide
lang: vi
title: "Máy chủ đầu vào của riêng bạn cho mạng chỉ mở trang web được duyệt"
description: "Kiểm tra địa chỉ trước khi trả thêm tiền, sau đó nối hai máy chủ thành một lối ra."
entrance: expert
order: 32
---

# Máy chủ đầu vào của riêng bạn cho mạng chỉ mở trang web được duyệt

[English](own-entry-server.md)

Trước tiên hãy đọc [Chỉ mở được các trang web được duyệt](allowed-sites-only.vi.md): trang đó nói rõ chi phí, ai sẽ biết bạn là ai và vì sao không ai đảm bảo được kết quả.

Hiện ứng dụng mới chỉ biết danh sách trang web được duyệt của một quốc gia, và cách này cần đến danh sách đó. Ở nơi khác, lần kiểm tra đầu tiên sẽ không cho câu trả lời rõ ràng.

Bạn cần [máy chủ riêng ở nước ngoài](own-server.vi.md) và tiền để thuê thêm máy chủ thứ hai ở trong nước, gọi là máy chủ đầu vào. Ứng dụng sẽ kiểm tra xem mạng có cho địa chỉ của máy chủ đó đi qua không trước khi bạn làm tiếp.

**Nút cần nhấn: Check from this computer (Kiểm tra từ máy tính này)**

## Cần làm gì

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download). Nhấn **All ways and settings → Find out why a site does not open** (Tất cả cách và cài đặt → Tìm hiểu lý do trang web không mở được), rồi nhấn **Only a few sites open here** (Ở đây chỉ mở được vài trang web). Ứng dụng sẽ dẫn bạn qua bảy bước.

1. **Kiểm tra mạng.** Tắt mọi VPN rồi nối máy tính vào [điểm phát sóng của điện thoại](allowed-sites-only.vi.md#trên-máy-tính). Nhấn **Check from this computer** (Kiểm tra từ máy tính này).
2. **Máy chủ ở nước ngoài.** Chọn máy chủ ở nước ngoài của bạn rồi nhấn **Continue** (Tiếp tục).
3. **Máy chủ đứng tên ai.** Đọc cảnh báo. Chỉ làm tiếp nếu bạn chấp nhận: đánh dấu **I understand that the provider knows who I am** (Tôi hiểu rằng nhà cung cấp biết tôi là ai) rồi nhấn **Continue** (Tiếp tục).
4. **Thuê máy chủ trong nước.** Đặt gói rẻ nhất, trả theo giờ. Ứng dụng sẽ hiện một dòng bắt đầu bằng `ssh-ed25519`: dán dòng đó vào ô yêu cầu khóa SSH khi đặt thuê. Nhập địa chỉ máy chủ mới rồi nhấn **Continue** (Tiếp tục).
5. **Kiểm tra địa chỉ của nó.** Kết nối lại vào điểm phát sóng điện thoại và nhấn **Check from this computer** (Kiểm tra từ máy tính này). Bước kiểm tra này mang tính quyết định.
   - **Địa chỉ mở được.** Chuyển sang bước 6.
   - **Không mở được.** Hãy đặt địa chỉ mới trước rồi mới xóa máy chủ cũ, nếu không bạn có thể nhận lại đúng địa chỉ cũ. Nhập địa chỉ mới rồi nhấn **Take another address** (Lấy địa chỉ khác).
6. **Thiết lập máy chủ.** Nối máy tính vào mạng Internet thông thường rồi nhấn **Start setting up** (Bắt đầu thiết lập). So sánh dấu vân tay với dấu vân tay trên trang web nhà cung cấp hosting. Giống nhau? Nhấn **They are the same** (Chúng giống nhau), đọc danh sách thay đổi rồi nhấn **Set up the server** (Thiết lập máy chủ).
7. **Kiểm tra cả hai máy chủ cùng nhau.** Quay lại điểm phát sóng rồi nhấn **Check from this computer** (Kiểm tra từ máy tính này). Khi thấy **Everything works** (Mọi thứ đều hoạt động), nhấn **Connect** (Kết nối).

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Ứng dụng hiển thị xem mạng có cho địa chỉ máy chủ đầu vào đi qua hay không -->

**Điều cần biết.** Hãy quyết định trước số tiền bạn sẵn sàng mất. Ứng dụng sẽ cộng dồn các khoản bạn đã trả để bạn biết mình đã chi bao nhiêu.

## Nếu không hoạt động

- **Ba địa chỉ liên tiếp đều không qua.** Nhấn **Another provider** (Nhà cung cấp khác) hoặc dừng tại đây. Thử thêm ở cùng chỗ đó hiếm khi có ích.
- **Bạn không thể kiểm tra từ máy tính này.** Nút **Ask someone who is there** (Nhờ người đang ở đó) sẽ tạo một liên kết. Người đó mở liên kết trong ứng dụng của họ rồi gửi kết quả lại cho bạn.
- **Đang chạy tốt rồi bỗng dừng.** Mở lại đúng mục đó và kiểm tra lại. Ứng dụng sẽ cho biết máy chủ nào trong hai máy không phản hồi.
- **Bạn muốn bỏ cuộc.** Xóa cả hai máy chủ trên trang web của nhà cung cấp hosting, nếu không bạn sẽ tiếp tục bị tính tiền.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
