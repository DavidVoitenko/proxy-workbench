---
layout: guide
lang: vi
title: "Cách tắt hoặc gỡ bất kỳ VPN nào"
description: "Tắt hoặc xóa VPN trên iPhone, Android, Windows hoặc Mac và khôi phục Internet nếu bị mất mạng."
entrance: both
order: 6
---

# Cách tắt hoặc gỡ bất kỳ VPN nào

[English](turn-off-vpn.md)

Tắt VPN chỉ tạm dừng nó trên thiết bị, còn gỡ bỏ sẽ xóa hẳn. Gói trả phí vẫn tiếp tục gia hạn trong cả hai trường hợp: xem [cách hủy gói](cancel-vpn-subscription.vi.md). Thiết bị này do cơ quan hoặc trường học cấp? Hãy hỏi người phụ trách trước.

## iPhone và iPad

1. Mở **Cài đặt → Cài đặt chung → Quản lý VPN & Thiết bị**.
2. Để tắt VPN, hãy ngắt kết nối ngay tại đó.
3. Để xóa VPN, chạm biểu tượng chữ “i” bên cạnh, chọn **Xóa VPN** rồi xác nhận ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. Xóa luôn ứng dụng VPN đó: chạm giữ biểu tượng ứng dụng, chọn **Xóa ứng dụng** rồi xóa ([Apple](https://support.apple.com/en-us/101550)).

## VPN trên iPhone tự bật lại

- **Kết nối theo yêu cầu.** Chạm chữ “i” bên cạnh VPN. Nếu thấy **Kết nối theo yêu cầu** (Connect On Demand), hãy tắt nó đi.
- **Ứng dụng.** Ứng dụng VPN có thể tự thêm lại cấu hình VPN. Hãy tắt tự động kết nối trong ứng dụng, hoặc xóa ứng dụng.
- **Hồ sơ cấu hình.** Trong **Cài đặt → Cài đặt chung → Quản lý VPN & Thiết bị**, chạm vào hồ sơ không muốn dùng, chọn **Xóa cấu hình** rồi khởi động lại iPhone. Các cài đặt và ứng dụng đi kèm hồ sơ đó cũng sẽ bị xóa ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. Mở **Cài đặt → Mạng và Internet → VPN**. Tên mục có thể khác tùy dòng máy: nếu không thấy, hãy gõ “VPN” vào ô tìm kiếm trong cài đặt.
2. Chạm biểu tượng bánh răng cạnh VPN rồi tắt VPN đi. **VPN luôn bật** có đang bật không? Hãy tắt cả mục đó.
3. Để xóa VPN, chạm **Quên** ([Google](https://support.google.com/android/answer/9089766)).
4. VPN đi kèm với một ứng dụng? Trong **Google Play**, chạm ảnh hồ sơ của bạn, chọn **Quản lý ứng dụng và thiết bị**, **Quản lý**, chọn ứng dụng rồi chạm **Gỡ cài đặt** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Để tắt, nhấn biểu tượng mạng trên thanh tác vụ rồi tắt VPN. Bạn cũng thấy các VPN đó trong **Cài đặt → Mạng và Internet → VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. VPN có chương trình riêng: mở **Cài đặt → Ứng dụng → Ứng dụng đã cài đặt**, tìm ứng dụng, nhấn dấu ba chấm rồi chọn **Gỡ cài đặt** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Kết nối được thêm thủ công vào Windows có thể xóa bằng PowerShell: `Get-VpnConnection` hiện danh sách tên, `Remove-VpnConnection -Name "the name"` xóa một kết nối ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. Mở **Cài đặt hệ thống** rồi nhấn **VPN** ở bên trái. Tắt công tắc.
2. Để xóa, nhấn chữ “i” bên cạnh, rồi chọn **Xóa cấu hình** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). Mục **Kết nối theo yêu cầu** (Connect on demand) nằm ngay trên trang đó: hãy tắt nếu VPN cứ tự bật lại.
3. Hồ sơ cấu hình: **Cài đặt hệ thống → Cài đặt chung → Quản lý thiết bị**, chọn hồ sơ rồi xóa ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. Ứng dụng: chạy trình gỡ cài đặt nếu có, nếu không hãy kéo ứng dụng từ thư mục **Ứng dụng** vào Thùng rác ([Apple](https://support.apple.com/en-us/102610)).

## Mất Internet sau khi dùng VPN

VPN có thể để sót cài đặt proxy hoặc DNS. Trước tiên hãy khởi động lại máy tính, rồi kiểm tra tại đây. Trên máy tính cơ quan, các cài đặt này có thể được đặt có chủ đích.

- **Windows, proxy.** **Cài đặt → Mạng và Internet → Proxy**: nhấn **Thiết lập** cạnh **Dùng máy chủ proxy**, tắt nó đi rồi nhấn **Lưu**. Làm tương tự với **Dùng tập lệnh thiết lập** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Cài đặt → Mạng và Internet → Wi-Fi** hoặc **Ethernet**, mở mạng của bạn, nhấn **Chỉnh sửa** cạnh **Gán IP**, chọn **Tự động (DHCP)** rồi nhấn **Lưu** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Hãy ghi lại giá trị cũ trước.
- **Mac, proxy.** **Cài đặt hệ thống → Mạng**, chọn kết nối của bạn, **Chi tiết → Proxy**: tắt các proxy bạn không tự thiết lập rồi nhấn **OK**.
- **Mac, DNS.** Ngay trong **Chi tiết**, chọn **DNS**: chọn máy chủ bạn không thêm vào rồi nhấn nút dấu trừ ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Nếu VPN là Proxy Workbench

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

- **Disconnect** (Ngắt kết nối) trả lại các cài đặt Internet mà ứng dụng đã thay đổi.
- Sau khi bị treo, hãy mở lại ứng dụng. Nếu ứng dụng báo cài đặt chưa được khôi phục, nhấn **Details** (Chi tiết), rồi nhấn **Restore the settings** (Khôi phục cài đặt).
- Bạn đã bật DNS mã hóa cho toàn bộ máy tính? Nhấn **Put the previous settings back** (Đặt lại cài đặt trước đó).
- Để gỡ sạch mọi thứ, làm theo hướng dẫn [Gỡ ứng dụng](remove-the-app.vi.md).

Ứng dụng chỉ hoàn tác những thay đổi do chính nó tạo ra. Những gì VPN khác để lại, bạn cần tự xóa theo các bước ở trên.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
