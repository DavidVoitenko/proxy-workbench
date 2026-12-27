---
layout: guide
lang: vi
title: "DNS mã hóa trong một tệp và proxy Wi-Fi một dòng"
description: "Những gì Proxy Workbench hiện có cho iPhone mà không cần cài ứng dụng: hồ sơ DNS mã hóa và proxy Wi-Fi tự động một dòng."
entrance: open
order: 14.6
---

# DNS mã hóa trong một tệp và proxy Wi-Fi một dòng

[English](iphone-dns-proxy.md)

Cả hai cách đều đã có sẵn trong Proxy Workbench và hoạt động qua máy tính trong cùng mạng Wi-Fi: hồ sơ DNS mã hóa được mở từ terminal, còn proxy Wi-Fi một dòng nằm ngay trong ứng dụng trên máy tính. Cả hai cách đều không thay thế được VPN đầy đủ khi bạn ra khỏi Wi-Fi tại nhà.

## DNS mã hóa trong một tệp (iOS 14 trở lên)

Hồ sơ `.mobileconfig` mã hóa các truy vấn DNS qua Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) hoặc AdGuard (`adguard`). Đây không phải là VPN: nó chỉ che truy vấn DNS khỏi các biện pháp chặn đơn giản và không đổi địa chỉ IP của bạn ([Proxy, VPN, Tor hay DNS](vpn-proxy-tor-dns.vi.md)).

1. Trong terminal trên máy tính, chạy lệnh:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   Bạn có thể thay `cloudflare` bằng `google`, `quad9` hoặc `adguard`.
2. Quét mã QR bằng camera iPhone trên cùng mạng Wi-Fi rồi mở trang bằng **Safari** (trình duyệt khác sẽ không cài được hồ sơ). Cảnh báo về chứng chỉ máy tính là bình thường: chỉ tiếp tục nếu địa chỉ khớp.
3. Chạm **Download the setting** (Tải cài đặt) và **Cho phép**.
4. Trong vòng 8 phút, mở **Cài đặt → Đã tải về hồ sơ** rồi chạm **Cài đặt** ([Apple](https://support.apple.com/102400)).

Để xóa hồ sơ sau này, mở **Cài đặt → Cài đặt chung → VPN & Quản lý thiết bị** rồi chạm **Xóa hồ sơ** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Hiện chưa có nút trong ứng dụng máy tính hoặc tệp `.mobileconfig` tải trực tiếp trên trang web: tạm thời cách này chỉ chạy từ terminal. Xem thêm chi tiết: [Kết nối điện thoại từ máy tính](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Proxy một dòng trong Wi-Fi

Cách này đưa Safari và hầu hết ứng dụng iPhone đi qua kết nối Proxy Workbench trên máy tính mà không cần cài ứng dụng nào trên iPhone ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)). Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh, nên tên các nút được ghi bằng tiếng Anh kèm nghĩa trong ngoặc.

1. Trên máy tính, mở **Internet**, nhấn **Connect** (Kết nối) và chờ thấy **You are connected** (Đã kết nối).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt) → **Connect a phone, a TV, a console or a router** (Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến) → **iPhone** → **Without apps, over this Wi-Fi** (Không cần ứng dụng, qua Wi-Fi này). (Terminal: `proxy-workbench unblock share --wifi`.)
3. Quét mã QR trên iPhone rồi chạm **Sao chép địa chỉ** (Copy the address).
4. Mở **Cài đặt → Wi-Fi**, chạm vào chữ “i” bên cạnh mạng của bạn, mở **Định cấu hình proxy** ở dưới cùng, chọn **Tự động**, dán địa chỉ vào ô **URL** rồi chạm **Lưu**.
5. Quay lại trang trên điện thoại rồi chạm **Kiểm tra** (Check).

**Giới hạn:** cách này chỉ hoạt động khi máy tính đang bật trong cùng mạng Wi-Fi (chưa có proxy một dòng từ xa khi không có máy tính bên cạnh). Cuộc gọi, trò chơi, email và một số ứng dụng nhắn tin đi vòng qua máy tính. Khi dùng xong, hãy chuyển **Định cấu hình proxy** về **Tắt**, nếu không các trang web sẽ bị treo khi máy tính đã tắt. Xem thêm chi tiết: [Kết nối iPhone: ba cách](phone-iphone.vi.md#2-không-cần-ứng-dụng-qua-wi-fi-này).

Nếu máy tính dùng máy chủ miễn phí, người lạ vận hành chúng và thấy bạn mở những trang web nào. Đừng nhập mật khẩu hay mở ngân hàng qua các máy chủ này.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
