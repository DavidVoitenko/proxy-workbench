---
layout: guide
lang: vi
title: "VPN tự đổi máy chủ trên iPhone"
description: "Chỉ cần thêm cấu hình vào ứng dụng miễn phí một lần. Sau đó danh sách máy chủ tự cập nhật và ứng dụng tự chuyển sang máy chủ còn hoạt động."
entrance: open
order: 14.05
---

# VPN tự đổi máy chủ trên iPhone

[English](iphone-auto-switch.md)

Máy chủ miễn phí có thể ngừng phản hồi bất cứ lúc nào. Thêm cấu hình của chúng tôi để ứng dụng có thể chọn trong số tối đa 48 máy chủ đã qua kiểm tra. Ứng dụng kiểm tra và chuyển sang máy chủ còn hoạt động. Cấu hình tự cập nhật.

## [QR · Điện thoại và thiết bị khác](phone-iphone.vi.md)

**Điện thoại và thiết bị khác → iPhone và Apple TV → VPN tự động đổi máy chủ**

Cài ứng dụng sing-box miễn phí trên iPhone hoặc iPad. Trong ứng dụng, chọn New Profile → Scan QR Code. Lưu hồ sơ và cho phép dùng VPN. Trên máy Mac, dán liên kết vào một hồ sơ mới loại Remote trong sing-box.

## Các bước thiết lập

Mở [trang VPN cho iPhone](https://proxyworkbench.com/iphone.vi.html) trong Safari.

1. Chạm vào **Cài sing-box từ App Store**. Nếu đã cài ứng dụng, hãy chuyển sang bước tiếp theo.
2. Giữ **Tất cả quốc gia** hoặc chạm vào **Chọn quốc gia**. Chạm vào **Thêm vào sing-box**, chọn **Mở** rồi xác nhận nhập cấu hình. Trong sing-box, chạm vào **Import**, rồi **Create**.
3. Lần đầu, chạm vào **Install Network Extension** trong sing-box, rồi **Cho phép**, và nhập mật mã iPhone của bạn. Chọn cấu hình mới rồi chạm vào ▶︎. Trên trang thiết lập, chạm vào **Kiểm tra VPN**.

Bạn muốn chọn quốc gia riêng cho từng trang web hoặc chặn quảng cáo? Ở bước 2, giữ **Tất cả quốc gia** và đánh dấu **Cấu hình tùy chỉnh**. Ban đầu tùy chọn này tắt. Trang sẽ kiểm tra danh sách trên GitHub. Nếu không tìm thấy cấu hình tùy chỉnh, cấu hình thường vẫn được chọn. Bỏ dấu chọn để quay về cấu hình thường.

Bạn cũng có thể chọn Karing, Hiddify hoặc Clash Mi. Tên ứng dụng sẽ hiện trên nút. Cấu hình tùy chỉnh dùng được với sing-box và Clash Mi.

## Thay đổi cài đặt trong cùng một cấu hình

Mở **Groups** trong sing-box 1.14 hoặc các nhóm proxy trong Clash Mi. Cấu hình thường ở địa chỉ cũ vẫn giữ nguyên. Với cấu hình tùy chỉnh, ứng dụng kiểm tra thêm máy chủ và tải danh sách quảng cáo từ GitHub qua VPN. Lần khởi động đầu tiên có thể thất bại nếu không tải được danh sách.

- **Quốc gia** ban đầu được đặt là **Nhanh nhất**. Mỗi lá cờ đại diện cho ít nhất hai máy chủ ở quốc gia đó. Ứng dụng tự chọn một trong số này. Tên quốc gia nay hiển thị theo ngôn ngữ của cấu hình. Nếu sau khi cập nhật, mã quốc gia cũ chuyển về **Nhanh nhất**, hãy chọn lại quốc gia theo tên. Các nhóm trang web có thể trở về **Như các trang khác**.
- **Trang web** được chia thành các nhóm riêng cho YouTube, Instagram và Facebook, TikTok, X, Telegram, ChatGPT và AI khác, phim và video, nhạc, trò chơi. Chọn một quốc gia hoặc quay về **Như các trang khác**.
- **Quảng cáo và theo dõi** ban đầu được đặt là **Hiện**. Chọn **Chặn** để ngăn kết nối đến các địa chỉ trong danh sách. Quảng cáo trong video vẫn có thể phát.
- **Ngân hàng và cửa hàng** ban đầu được đặt là **Qua VPN**. Nếu chọn **Trực tiếp** ở đây hoặc trong một nhóm trang web, các trang đó sẽ thấy địa chỉ IP của bạn. Danh sách chỉ gồm những tên trang web đã biết. Các địa chỉ khác và ứng dụng kết nối bằng IP vẫn đi qua VPN.
- **Bảo vệ hai lớp** ban đầu tắt. Dùng **Mode** trên bảng điều khiển sing-box hoặc nhóm Bảo vệ hai lớp trong Clash Mi. Khi bật, các kết nối mới đi qua hai máy chủ ở hai quốc gia khác nhau. Lựa chọn quốc gia và các ngoại lệ kết nối trực tiếp tạm thời không có hiệu lực. Trong sing-box, việc chặn quảng cáo cũng tạm dừng. Nếu không có cặp máy chủ phù hợp, các trang web phải chờ. Chúng tôi tìm dấu hiệu cho thấy các máy chủ có cùng chủ sở hữu nhưng không thể xác minh ai sở hữu từng máy chủ.

Sau khi đổi chế độ, đóng các kết nối hiện tại và mở lại trang web. Để khôi phục cài đặt ban đầu, hãy tắt bảo vệ hai lớp rồi chọn mục đầu tiên trong mỗi nhóm. Để ngừng kiểm tra thêm và tải danh sách, chuyển về cấu hình thường.

## Để VPN tự bật

Trong sing-box, mở **Settings** → **On Demand Rules** và chọn **Always On**. iPhone sẽ bật lại VPN khi thoát chế độ ngủ hoặc khi đổi mạng. Xem [cách để VPN tự bật](iphone-auto-vpn.vi.md).

## Điều cần biết

- Khi VPN đang bật mà máy chủ mất kết nối, các trang web phải chờ. Ngoại lệ là những trang bạn đã chủ động đặt thành Trực tiếp.
- Bạn vẫn dùng được máy in và TV trên mạng Wi-Fi của mình.
- Người lạ vận hành máy chủ và thấy bạn mở trang nào. Đừng nhập mật khẩu hay truy cập ngân hàng qua các máy chủ này. Các ứng dụng do bên khác phát triển.

## Nếu không kết nối được

- **Vẫn hiện quốc gia của bạn?** Có thể máy chủ đặt tại nước bạn. Kiểm tra cấu hình và công tắc VPN trong sing-box. Chọn quốc gia khác rồi chạm lại vào **Kiểm tra VPN**.
- **Không có mạng?** Kết nối Wi-Fi hoặc bật dữ liệu di động rồi chạm vào **Kiểm tra VPN**.
- **Danh sách đã hơn một ngày chưa cập nhật?** Chạm vào **Cập nhật danh sách** rồi làm mới cấu hình trong sing-box.
- **Chạm vào nút nhưng không có gì mở ra.** Hãy cài ứng dụng trước rồi chạm lại.
- **Trang không tải được danh sách.** Mở “Nút không hoạt động?” ở cuối trang và tự sao chép địa chỉ cấu hình vào ứng dụng.
- **Ứng dụng vẫn giữ máy chủ cũ.** Mở cấu hình trong sing-box và bật **Auto Update**.

Các địa chỉ này chỉ dành cho hồ sơ thông thường của tất cả quốc gia. Nếu muốn dùng một quốc gia hoặc hồ sơ có nút điều khiển, hãy chọn trước rồi sao chép liên kết trên trang thiết lập.

Địa chỉ cấu hình cho sing-box, Karing và Hiddify là `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, còn cho Clash Mi là `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Xem thêm [VPN trên iPhone không cần máy tính](iphone-without-computer.vi.md) · [ứng dụng miễn phí cho iPhone](iphone-apps.vi.md).

Tắt VPN trong sing-box. Nếu VPN tự kết nối lại, hãy tắt kết nối theo yêu cầu trong phần cài đặt VPN.

[Thêm Proxy Workbench vào Màn hình chính](iphone-home-screen.vi.md) · [Không cần ứng dụng hay App Store](iphone-built-in-vpn.vi.md) · [Telegram](iphone-telegram.vi.md)

Bạn gặp trục trặc? Hãy hỏi AI hoặc nhắn cho nhóm dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
