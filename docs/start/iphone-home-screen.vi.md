---
layout: guide
lang: vi
title: "Proxy Workbench trên Màn hình chính của iPhone"
description: "Thêm biểu tượng trong Safari, nhập cấu hình theo quốc gia rồi kết nối bằng phím tắt. Kiểm tra xem các trang web thấy bạn ở nước nào và lưu kết quả gần nhất để xem khi ngoại tuyến."
entrance: open
order: 14.06
---

# Proxy Workbench trên Màn hình chính của iPhone

[English](iphone-home-screen.md)

Mở [Proxy Workbench](https://proxyworkbench.com/my.vi.html) trong Safari trên iPhone hoặc iPad. Chạm vào **Chia sẻ → Thêm vào Màn hình chính**. Nếu thấy **Mở dưới dạng ứng dụng web**, hãy để tùy chọn này bật. Chạm vào **Thêm** rồi mở biểu tượng mới khi đang có mạng.

Chúng tôi tìm, kiểm tra và cập nhật danh sách máy chủ. [Ứng dụng sing-box của SagerNet và những người đóng góp](https://github.com/SagerNet/sing-box-for-apple) đảm nhiệm việc bật VPN. Ứng dụng được [cấp phép theo GPL 3 trở lên](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). Người lạ vận hành các máy chủ này và có thể thấy bạn truy cập trang nào. Tránh nhập mật khẩu và giao dịch ngân hàng.

## Kết nối lần đầu

1. Chạm vào **Thiết lập**, sau đó chọn [**Cài sing-box từ App Store**](https://apps.apple.com/app/id6785326793). Bỏ qua bước cài đặt nếu đã có ứng dụng.
2. Giữ **Tất cả quốc gia** hoặc chạm vào **Chọn quốc gia**. Chạm vào **Thêm vào sing-box**, chọn **Mở** rồi xác nhận nhập cấu hình. Trong sing-box, chạm vào **Import**, rồi **Create**.
3. Lần đầu, chạm vào **Install Network Extension** trong sing-box, rồi **Cho phép**, và nhập mật mã iPhone của bạn. Chọn cấu hình mới rồi chạm vào ▶︎. Trên trang thiết lập, chạm vào **Kiểm tra VPN**.

Bạn muốn chọn quốc gia riêng cho từng trang web hoặc chặn quảng cáo? Ở bước 2, giữ **Tất cả quốc gia** và đánh dấu **Cấu hình tùy chỉnh**. Ban đầu tùy chọn này tắt. Trang sẽ kiểm tra danh sách trên GitHub. Nếu không tìm thấy cấu hình tùy chỉnh, cấu hình thường vẫn được chọn. Bỏ dấu chọn để quay về cấu hình thường. Trong sing-box, mở [Groups](iphone-auto-switch.vi.md). Nếu đã thêm cả hai cấu hình, hãy chuyển về cấu hình thường trong sing-box.

## Kết nối bằng nút lớn

1. Trong **Phím tắt**, chạm vào **+** rồi tìm **sing-box**. Thêm **Start sing-box** và chọn cấu hình Proxy Workbench vừa dùng.
2. Đặt tên phím tắt là **Proxy Workbench**. Chạy phím tắt trong ứng dụng Phím tắt và kiểm tra kết nối trong sing-box.
3. Trong ứng dụng web của chúng tôi, mở **Kết nối bằng một lần chạm** và bật **Dùng phím tắt Proxy Workbench của tôi**. Bây giờ, nút **Kết nối** sẽ [chạy phím tắt đó](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS có thể yêu cầu xác nhận. Tắt tùy chọn để nút **Thiết lập** hiện lại. Để ngắt kết nối, dùng sing-box.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) dành cho iOS 16 trở lên. Các tác vụ hiện có tùy thuộc vào phiên bản ứng dụng và iOS. Nếu không thấy, trên iOS 16.4 trở lên, hãy thử tác vụ [Đặt VPN](https://support.apple.com/en-us/101583) của Apple. Chọn **Kết nối** và cấu hình VPN của **sing-box**. Nếu không thấy trong danh sách, hãy kết nối trong sing-box. Liên kết nhập chỉ thêm cấu hình.

Để đổi quốc gia, hãy thêm cấu hình mới và chọn cấu hình đó trong sing-box. Nếu phím tắt có chỉ định cấu hình, hãy chọn cấu hình mới ở đó nữa.

## Cách đọc kết quả kiểm tra

Khi bạn chạm vào **Kiểm tra VPN**, trang sẽ hỏi Cloudflare xem địa chỉ IP của bạn thuộc quốc gia nào. Hãy so sánh với quốc gia của bạn. Nếu giữ trang mở và kiểm tra lại, trang cũng so sánh hai địa chỉ. Kết quả chỉ mang tính tham khảo. Máy chủ VPN có thể ở nước bạn, còn proxy cũng có thể thay đổi địa chỉ. Chỉ iOS và sing-box mới xác nhận được trạng thái công tắc VPN. Để biết thêm, hãy [kiểm tra kết nối](https://proxyworkbench.com/vpn-check.vi.html).

Mở trang từ biểu tượng đã cài rồi bật **Giữ bản sao ngoại tuyến** trong mục **Thêm vào Màn hình chính**. Đợi đến khi thấy **Sẵn sàng dùng ngoại tuyến**. Thiết bị lưu trang, lựa chọn cấu hình, quốc gia và thời điểm kiểm tra gần nhất cùng số lượng máy chủ công khai. Địa chỉ IP không được lưu. Tắt tùy chọn để xóa bản sao. Safari và biểu tượng có thể lưu cài đặt riêng. Khi ngoại tuyến, bạn chỉ thấy kết quả kiểm tra gần nhất.

## Không hoạt động?

- **Vẫn hiện quốc gia của bạn?** Có thể máy chủ đặt tại nước bạn. Kiểm tra cấu hình và công tắc VPN trong sing-box. Chọn quốc gia khác rồi chạm lại vào **Kiểm tra VPN**.
- **Không có mạng?** Kết nối Wi-Fi hoặc bật dữ liệu di động rồi chạm vào **Kiểm tra VPN**.
- **Danh sách đã hơn một ngày chưa cập nhật?** Chạm vào **Cập nhật danh sách** rồi làm mới cấu hình trong sing-box.

1. Nếu không nhập được, mở **Không hoạt động?** và sao chép địa chỉ vào cấu hình từ xa mới trong sing-box. Đặt tên là **Proxy Workbench**.
2. Nếu phím tắt không chạy, hãy kiểm tra tên và cấu hình của phím tắt. Thử bật VPN trong sing-box.
3. Làm mới danh sách quốc gia và thử cấu hình khác. Xem [VPN trên iPhone không cần máy tính](iphone-without-computer.vi.md).

Bạn gặp trục trặc? Hãy hỏi AI hoặc nhắn cho nhóm dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
