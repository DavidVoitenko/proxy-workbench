---
layout: guide
lang: vi
title: "VPN không cần đăng ký, không quảng cáo, không giấy tờ"
description: "Proxy Workbench không cần tài khoản, không hiện quảng cáo và không hỏi hộ chiếu, email hay số điện thoại. Kết nối từng bước và biết điều cần kiểm tra."
entrance: open
order: 4.2
---

# VPN không cần đăng ký, không quảng cáo, không giấy tờ

[English](no-account-no-ads.md)

Proxy Workbench và **Workbench VPN** không cần đăng ký, không hiện quảng cáo và không yêu cầu giấy tờ, email, số điện thoại, thẻ ngân hàng hay xác minh độ tuổi. Hãy tải ứng dụng, mở lên và nhấn **Connect** (Kết nối; trên Android là **Kết nối**).

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.vi.html">Tải Proxy Workbench</a></p>

## Cách kết nối không cần đăng ký

1. Tải Proxy Workbench cho máy tính hoặc **Workbench VPN** cho Android từ [trang tải xuống](https://proxyworkbench.com/download.vi.html). Trên Windows và Mac, hãy kiểm tra mã SHA-256 trước ([cảnh báo tải xuống](../program/download-warnings.md#if-your-system-warns-about-a-download)).
2. Mở thẳng ứng dụng: không có màn hình đăng ký, mẫu email hay bước thanh toán nào.
3. Nhấn **Connect** (Kết nối; trên Android là **Kết nối**). Đọc thông báo lần đầu về máy chủ miễn phí, sau đó chạm **Đã hiểu, kết nối** (trên máy tính là **Got it, connect**), hoặc **Only without other people’s servers** (Chỉ không dùng máy chủ của người khác; trên Android là **Không dùng máy chủ của người khác**) để bỏ qua chúng.
4. Chờ hiện **You are connected** (Đã kết nối; hoặc **Đã kết nối** trên Android). Khi dùng xong, nhấn **Disconnect** (Ngắt kết nối; trên Android là **Ngắt kết nối**).

Với iPhone hoặc iPad, xem [VPN miễn phí trên iPhone không cần máy tính](iphone-without-computer.vi.md). Nếu chỉ muốn dùng trong trình duyệt mà không cài phần mềm máy tính, xem [Tiện ích trình duyệt](extension.vi.md).

## Cách hoạt động ở đây

- **Không có tài khoản.** Không có hồ sơ người dùng, đăng nhập hay máy chủ riêng của chúng tôi.
- **Không quảng cáo và không theo dõi.** Không có biểu ngữ, mạng quảng cáo, thống kê sử dụng hay báo cáo lỗi tự động. Mọi địa chỉ mà ứng dụng liên hệ đều được liệt kê trong [Quyền riêng tư](../privacy.md).
- **Không giấy tờ.** Ứng dụng không bao giờ hỏi hộ chiếu, giấy tờ tùy thân, số điện thoại, email hay phương thức thanh toán.
- **Mã nguồn mở và tệp đã kiểm tra.** Mã nguồn mở ([AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) trên máy tính, [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) trên Android) kèm mã kiểm tra SHA-256 cho bản phát hành.

## Những điều nên kiểm tra ở mọi VPN miễn phí

- **Vì sao nó miễn phí?** Máy chủ tốn tiền. Hãy kiểm tra xem ứng dụng kiếm tiền từ quảng cáo, bán dữ liệu duyệt web hay gói trả phí. Proxy Workbench đọc các danh sách mở gồm máy chủ của bên thứ ba thay vì tự vận hành hệ thống máy chủ trả phí.
- **Quyền của ứng dụng.** Trên Android, **Workbench VPN** chỉ xin quyền VPN, quyền máy ảnh khi quét mã QR, và quyền tự cập nhật chính nó ([hướng dẫn về quyền](android-permissions.vi.md)).
- **Thoát sạch sẽ và quyền kiểm soát.** Nên ưu tiên công cụ mã nguồn mở cho phép bạn [tắt hoặc gỡ VPN](turn-off-vpn.vi.md) gọn gàng và chuyển sang [máy chủ của riêng bạn](own-server.vi.md) bất cứ khi nào cần tin cậy.

## Vì sao miễn phí mà không có quảng cáo hay tài khoản?

Proxy Workbench là chương trình mã nguồn mở kết nối bạn qua danh sách công khai gồm máy chủ và proxy của bên thứ ba, hoặc qua khóa của chính bạn. Ứng dụng không có gói thuê bao, không có mạng quảng cáo và không phải vận hành tài khoản người dùng.

## Không đăng ký có nghĩa là tôi vô hình không?

Không. Người vận hành máy chủ miễn phí vẫn thấy địa chỉ IP của bạn và tên các trang web bạn mở. Đừng bao giờ nhập mật khẩu, mở ngân hàng trực tuyến hay gửi giấy tờ qua máy chủ của người lạ ([Có an toàn không?](is-it-safe.vi.md)).

## Tôi có thể dùng trên điện thoại không cần tài khoản không?

Có. Trên Android 10 trở lên, cài **Workbench VPN** từ trang tải xuống và kết nối chỉ bằng một chạm mà không cần tạo hồ sơ ([hướng dẫn Android](phone-android.vi.md)).

## Nếu không hoạt động

- **Hệ thống cảnh báo tệp tải xuống chưa có chữ ký.** Đối chiếu SHA-256 trên trang tải xuống trước khi mở ([chi tiết](../program/download-warnings.md#if-your-system-warns-about-a-download)).
- **Không có máy chủ miễn phí nào phản hồi.** Nhấn **Try again** (Thử lại; trên Android là **Thử lại**), thử quốc gia khác hoặc đọc [Không hoạt động](it-does-not-work.vi.md).
- **Bạn cần đăng nhập ngân hàng hoặc tài khoản.** Máy chủ miễn phí thuộc về người lạ; hãy dùng [máy chủ của riêng bạn](own-server.vi.md) thay thế.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
