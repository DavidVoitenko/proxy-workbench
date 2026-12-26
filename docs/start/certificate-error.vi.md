---
layout: guide
lang: vi
title: "Lỗi chứng chỉ: bị giả mạo hay mạng bình thường?"
description: "Những gì cần kiểm tra khi trình duyệt cảnh báo về chứng chỉ, để phân biệt giả mạo với lỗi đồng hồ, Wi-Fi hoặc mạng công ty."
entrance: both
order: 2.5
---

# Lỗi chứng chỉ: bị giả mạo hay mạng bình thường?

[English](certificate-error.md)

Trình duyệt cảnh báo về chứng chỉ của trang web hoặc báo kết nối không riêng tư, và bạn cần biết có an toàn để tiếp tục không.

1. Dừng lại và không bấm tiếp. Tuyệt đối không nhập mật khẩu, thông tin thẻ hay mã xác nhận trên trang đang có cảnh báo chứng chỉ.
2. Kiểm tra ngày và giờ trên thiết bị. Đồng hồ hoặc múi giờ sai khiến chứng chỉ hợp lệ trông như hết hạn hoặc chưa có hiệu lực ([trợ giúp Chrome](https://support.google.com/chrome/answer/6098869), [trợ giúp Firefox](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Bật tự động cập nhật giờ rồi tải lại trang.
3. Kiểm tra Wi-Fi công cộng và máy chủ của người lạ. Ở khách sạn hoặc quán cà phê, hãy hoàn tất trang đăng nhập mạng trước. Nếu đang bật máy chủ miễn phí hoặc proxy, hãy ngắt kết nối hoặc đổi máy chủ. Xem thêm về [kiểm tra chứng chỉ](../vpn/certificate-errors.md) và cách ứng dụng xử lý máy chủ công khai ([Bảo vệ khỏi máy chủ của người lạ](../vpn/strangers-servers.md)).
4. Kiểm tra mạng công ty hoặc tính năng quét HTTPS của phần mềm diệt vi-rút. Mở chi tiết cảnh báo để xem đơn vị cấp chứng chỉ rồi hỏi quản trị viên IT. Để thử dịch vụ HTTPS nội bộ của riêng bạn trong Proxy Workbench, chỉ chấp nhận chứng chỉ gốc đã xác minh SHA-256 của quản trị viên cho riêng trang web đó ([CA doanh nghiệp cho một dịch vụ](../gateway/personal-ca.md), [CA doanh nghiệp](../gateway/corporate-ca.md)).
5. Dự kiến có một cảnh báo nội bộ khi truyền ngoại tuyến qua Wi-Fi. Khi nhận ứng dụng bằng [Chuyển ứng dụng không cần Internet](without-internet.vi.md), trình duyệt sẽ cảnh báo vì trang được phát từ thiết bị của người kia. Chỉ dùng mã QR do người bạn tin tưởng đưa. Kiểm tra địa chỉ trên màn hình của họ trước khi nhập số.
6. Kiểm tra xem có phải chỉ một trang bị lỗi trên nhiều mạng không. Nếu các trang HTTPS khác mở bình thường, có thể chủ trang web để chứng chỉ hết hạn hoặc cấu hình sai.

## Nếu không hiệu quả hoặc bạn đã lỡ bấm tiếp

Ngắt kết nối khỏi máy chủ của người lạ rồi chuyển về mạng bình thường hoặc [máy chủ riêng của bạn](own-server.vi.md). Nếu bạn đã nhập mật khẩu hoặc số thẻ sau khi có cảnh báo, hãy làm theo các bước khôi phục trong [An toàn đến mức nào?](is-it-safe.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
