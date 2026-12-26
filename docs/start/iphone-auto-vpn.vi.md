---
layout: guide
lang: vi
title: "Tự động bật VPN trên iPhone: Wi-Fi lạ và ứng dụng đã chọn"
description: "Cách tự động bật VPN trên iPhone bằng Phím tắt, Kết nối theo yêu cầu và những gì trình tạo hồ sơ cấu hình của chúng tôi hỗ trợ."
entrance: open
order: 14.1
---

# Tự động bật VPN trên iPhone: Wi-Fi lạ và ứng dụng đã chọn

[English](iphone-auto-vpn.md)

Không cần máy tính, iPhone của bạn vẫn có thể tự động bật VPN khi bạn mở một ứng dụng đã chọn hoặc rời khỏi Wi-Fi tại nhà bằng ứng dụng **Phím tắt** của Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) và [Karing](https://apps.apple.com/app/id6472431552). Để giữ VPN luôn bật liên tục, hãy dùng **Kết nối theo yêu cầu** (Connect On Demand) của iOS ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Khi mở ứng dụng đã chọn

Hiddify không có tác vụ Phím tắt để bật đường hầm từ bên ngoài ứng dụng, vì vậy hãy dùng **Karing**. Hãy kết nối thủ công trong Karing một lần trước để iOS lưu cấu hình VPN.

1. Mở **Phím tắt** rồi vào thẻ **Tự động hóa**.
2. Chạm **+** rồi chọn **Ứng dụng**.
3. Chọn ứng dụng bạn muốn, giữ nguyên **Được mở**, chọn **Chạy ngay lập tức** rồi chạm **Tiếp**.
4. Chạm **Tự động hóa trống mới**, tìm **Karing**, thêm tác vụ bật tắt VPN của ứng dụng và đặt **ON** sang bật.
5. Chạm **Xong**. Để tắt VPN khi đóng ứng dụng, tạo tự động hóa thứ hai với **Được đóng** và đặt công tắc sang tắt.

Trên một số phiên bản iOS, nút bật tắt của Karing trong Phím tắt có thể không cập nhật trạng thái: nếu gặp tình trạng này, hãy chạm trực tiếp vào chiếc khiên bên trong Karing.

## Khi dùng Wi-Fi lạ

Phím tắt kích hoạt theo tên mạng cụ thể chứ không theo mọi mạng Wi-Fi lạ, vì vậy hãy chọn mạng Wi-Fi tại nhà của bạn:

1. Trong **Phím tắt**, mở **Tự động hóa → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Chọn mạng Wi-Fi tại nhà, chọn khi ngắt kết nối khỏi mạng đó, chọn **Chạy ngay lập tức** và thêm tác vụ **Karing** để bật VPN.
3. Tạo tự động hóa thứ hai để tắt **Karing** khi bạn kết nối lại vào Wi-Fi tại nhà.

Để giữ VPN luôn kết nối, mở **Cài đặt → VPN**, chạm vào chữ “i” bên cạnh **Karing** rồi bật **Kết nối theo yêu cầu** (hoặc **Always keep connected** bên trong Karing).

Nếu VPN cứ tự bật lên và bạn muốn dừng lại, xem [Cách tắt hoặc xóa mọi VPN](turn-off-vpn.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
