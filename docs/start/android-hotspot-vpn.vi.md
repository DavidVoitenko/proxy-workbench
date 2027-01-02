---
layout: guide
lang: vi
title: "Điểm phát sóng Android không chia sẻ VPN"
description: "Vì sao điểm phát sóng Android thông thường bỏ qua VPN, và cách chia sẻ Workbench VPN cho laptop, máy tính bảng, TV hoặc máy chơi game."
entrance: open
order: 2.2
---

# Điểm phát sóng Android không chia sẻ VPN

[English](android-hotspot-vpn.md)

Android tiêu chuẩn gửi dữ liệu từ điểm phát sóng thẳng tới nhà mạng di động và bỏ qua mọi ứng dụng VPN ([điểm phát sóng Android](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). Đó là lý do các thiết bị kết nối vào điểm phát sóng vẫn thấy địa chỉ thường ngày của bạn. Để đưa chúng đi qua VPN, hãy bật **Chia sẻ VPN** trong **Workbench VPN**.

Khi bật điểm phát sóng, **Workbench VPN** hiển thị dòng này trên màn hình chính: **“Bạn đang chia sẻ Internet. Các thiết bị đó kết nối ngoài VPN.”**

**Nút cần chạm: Chia sẻ VPN** (trên Android)

## Cách chia sẻ VPN trên Android

1. Kết nối **Workbench VPN** qua một máy chủ. Chế độ không dùng máy chủ không chia sẻ được.
2. Bật điểm phát sóng trên điện thoại, hoặc kết nối cả hai thiết bị vào cùng một mạng Wi-Fi.
3. Trên trang chính, chạm **Chia sẻ VPN cho TV** (hoặc mở **Thêm → Chia sẻ VPN**) rồi chạm **Bật chia sẻ**. Một mã QR, **Địa chỉ** và **Cổng** sẽ hiện ra (thường là cổng `8899`).
4. Kết nối thiết bị kia vào cùng điểm phát sóng hoặc Wi-Fi rồi cài đặt:
   - **Điện thoại hoặc máy tính bảng:** hướng máy ảnh vào mã QR. Một trang cài đặt có hướng dẫn và nút sao chép sẽ mở ra. Trên iPhone và iPad, vào **Cài đặt → Wi-Fi → i → Định cấu hình proxy → Tự động** rồi nhập địa chỉ `/proxy.pac` từ trang đó. Trên một điện thoại Android khác có **Workbench VPN**, chạm **Kết nối qua điện thoại này**.
   - **Máy tính, TV hoặc máy chơi game:** mở cài đặt mạng, chọn proxy thủ công rồi nhập **Địa chỉ** và **Cổng** hiện trên điện thoại. Để trống tên đăng nhập và mật khẩu.
5. Khi thiết bị kia thực sự mở một trang web qua proxy, điện thoại đầu tiên sẽ hỏi thiết bị đó có phải của bạn không. Chạm **Có, cho phép**.

Việc chỉ mở trang cài đặt hoặc `/proxy.pac` sẽ chưa hiện hộp thoại xác nhận. Mỗi thiết bị chỉ được phép trong phiên này.

## Dữ liệu nào đi qua VPN

- Qua cài đặt proxy (máy tính, iPhone, iPad, TV, máy chơi game): trình duyệt, video và nội dung tải xuống đi qua điện thoại (chỉ TCP). Hầu hết trò chơi trực tuyến dùng UDP và các ứng dụng bỏ qua cài đặt proxy sẽ đi vòng ngoài.
- **Trên điện thoại Android khác có Workbench VPN:** mọi ứng dụng đều đi qua điện thoại đầu tiên, kể cả cuộc gọi và trò chơi dùng UDP nếu máy chủ đang dùng hỗ trợ UDP.
- **Android TV hoặc đầu thu TV:** tốt hơn nên cài [Workbench VPN trực tiếp trên TV](android-tv.vi.md).

Chi tiết và cách khắc phục: [TV, máy chơi game hoặc bộ định tuyến: từ điện thoại Android](tv-console-router.vi.md#từ-điện-thoại-android).

## Khi dùng xong

1. Chạm **Ngắt kết nối** cạnh từng thiết bị, hoặc **Tắt chia sẻ** trên Android để dừng tất cả. Chia sẻ cũng tự tắt nếu mất VPN hoặc Wi-Fi.
2. Trên thiết bị kia, chuyển proxy thủ công hoặc tự động về **Tắt**, nếu không thiết bị sẽ không có Internet.

Đừng mở ngân hàng hoặc nhập mật khẩu qua máy chủ miễn phí của người lạ ([An toàn đến mức nào?](is-it-safe.vi.md)).

Để kết nối điện thoại thứ hai, máy tính qua cáp USB, dùng điện thoại làm proxy, hoặc ba cách với iPhone, xem [Chia sẻ VPN từ điện thoại cho điện thoại khác hoặc máy tính](share-from-phone.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
