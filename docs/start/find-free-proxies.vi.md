---
layout: guide
lang: vi
title: "Tìm proxy miễn phí đang hoạt động"
description: "Thu thập proxy miễn phí từ các danh sách mở và chỉ giữ lại proxy mở được trang web bạn cần."
entrance: proxies
order: 20
---

# Tìm proxy miễn phí đang hoạt động

[English](find-free-proxies.md)

Proxy là máy tính của người khác giúp chuyển tiếp yêu cầu của bạn. Khi đó trang web thấy địa chỉ của proxy thay vì của bạn. Các danh sách mở chứa hàng nghìn proxy miễn phí nhưng phần lớn đã chết. Ứng dụng sẽ thử lần lượt cho đến khi tìm đủ proxy hoạt động.

Ứng dụng bắt đầu bằng một danh sách đã được kiểm tra vài giờ trước, và lấy thêm các danh sách mở khác nếu thiếu. Dù thế nào, ứng dụng vẫn kiểm tra lại từng proxy trên chính thiết bị của bạn.

> **Bạn chỉ muốn mở các trang web bị chặn?** Vậy hãy [nhấn một nút](connect.vi.md): cách đó dễ và nhanh hơn.

Cách này dùng được trên máy tính và [trên điện thoại Android](#trên-điện-thoại-android).

**Nút cần nhấn: Find (Tìm)**

## Cách làm

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Check** (Kiểm tra) ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhập trang web mà proxy phải mở được, hoặc để trống. Chỉ kiểm tra các trang web mà bạn được phép kiểm tra.
3. Nhấn **Find** (Tìm). Dòng bên dưới sẽ đếm: **Found 7 / 20** (Đã tìm thấy 7 / 20). Việc tìm kiếm mất tối đa ba phút.
4. Nhấn **Copy** (Sao chép). Các địa chỉ hoạt động đã nằm trong bộ nhớ tạm, mỗi dòng một địa chỉ.
5. Dán một địa chỉ, hoặc cả danh sách nếu chương trình của bạn hỗ trợ danh sách, vào phần cài đặt proxy của nó. Hoặc để ứng dụng tự đổi proxy: [Một địa chỉ cho chương trình của tôi](one-address.vi.md).

![Ứng dụng đã tìm thấy các proxy đang hoạt động](../assets/screenshots/open/quick-start-found.webp)

## Trên điện thoại Android

1. Trong [Workbench VPN](phone-android.vi.md), chạm **Thêm**, sau đó chạm **Proxy miễn phí**.
2. Chạm **Tìm proxy**. Những proxy đầu tiên thường hiện ra trong mười giây. Quá trình dừng khi đủ 30 proxy, sau bốn phút, hoặc khi bạn rời trang.
3. Bạn cần một quốc gia cụ thể hoặc chỉ **HTTP** hay **SOCKS5**? Hãy chọn ở phía trên danh sách.
4. Chạm vào một proxy để sao chép địa chỉ hoặc kết nối qua nó. **Sao chép tất cả** lấy toàn bộ danh sách.

**Điều cần biết.** Người lạ vận hành các proxy miễn phí: đừng bao giờ nhập mật khẩu hay mở ngân hàng qua chúng.

## Nếu không hoạt động

- **Tìm thấy ít hoặc không có proxy nào.** Mở **More settings** (Cài đặt thêm), xóa trống ô **Countries** (Quốc gia), đánh dấu **All enabled sources** (Tất cả nguồn đã bật) rồi nhấn **Find** (Tìm) lại.
- **Proxy không mở được Telegram hoặc YouTube.** Mở **More settings** (Cài đặt thêm), chọn dịch vụ đó trong **What do you need?** (Bạn cần gì?) rồi tìm lại.
- **Proxy chậm, hoặc trang web tưởng bạn là robot.** Đánh dấu **Only fast** (Chỉ proxy nhanh) hoặc **Only clean** (Chỉ địa chỉ sạch) dưới nút **Find** (Tìm) rồi tìm lại. Việc tìm kiếm sẽ lâu hơn.
- **“Service unavailable.” (Dịch vụ không khả dụng.)** Chính trang web đó không trả lời hoặc yêu cầu bạn chờ. Hãy kiểm tra địa chỉ và thử lại sau.
- **Một giờ trước còn dùng được, giờ không còn nữa.** Điều đó bình thường với proxy miễn phí. Hãy kiểm tra lại ngay trước khi dùng.
- **Bạn muốn biết vì sao một proxy lỗi.** Chọn **Proxies** (Proxy) ở bên trái, mở **More settings** (Cài đặt thêm) rồi chọn **Failed** (Không hoạt động).
- **Mạng nhà bị chậm trong lúc tìm.** Mở nhiều kết nối cùng lúc có thể làm quá tải bộ định tuyến nhỏ. Ứng dụng sẽ tự chậm lại khi bộ định tuyến từ chối. Hãy chờ quá trình tìm kiếm kết thúc.
- **Tên các mục ở bên trái khác đi.** **Advanced mode** (Chế độ nâng cao) đang bật. Nhấn vào nút đó ở phía trên để quay lại giao diện đơn giản như trên trang này.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
