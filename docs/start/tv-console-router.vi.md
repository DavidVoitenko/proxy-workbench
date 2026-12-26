---
layout: guide
lang: vi
title: "TV, máy chơi game hoặc bộ định tuyến"
description: "Dùng VPN cho TV, PlayStation, Switch, Xbox, Apple TV hoặc cả ngôi nhà."
entrance: open
order: 16
---

# TV, máy chơi game hoặc bộ định tuyến

[English](tv-console-router.md)

Không phải lúc nào cũng cài được VPN lên máy chơi game hoặc TV. Proxy là địa chỉ của điện thoại hoặc máy tính giúp chuyển lưu lượng web qua VPN. Máy tính, điện thoại Android hoặc bộ định tuyến của bạn có thể giúp. Hãy tìm thiết bị của bạn.

| Thiết bị | Cách hỗ trợ | Máy tính có cần bật liên tục không? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.vi.md), [Nintendo Switch và Switch 2](nintendo-switch.vi.md), TV có cài đặt proxy | Địa chỉ và cổng từ điện thoại Android hoặc máy tính | Có (hoặc điện thoại) |
| [Điện thoại Android cũ hơn Android 10](#old-phone) | Địa chỉ và cổng từ máy tính | Có |
| [Android TV, Google TV, đầu TV, Fire TV](android-tv.vi.md) | Ứng dụng của chúng tôi cài ngay trên TV | Không |
| [Xbox (Series X, Series S, One)](xbox.vi.md) | Điểm phát sóng Windows, cáp Ethernet từ Windows, bộ định tuyến hoặc [cổng Linux cắm dây](home-gateway.vi.md) | Có, hoặc bộ định tuyến / Linux |
| [Apple TV (tvOS)](apple-tv.vi.md) | Ứng dụng miễn phí trên App Store (tvOS 17+), [cổng Linux cắm dây](home-gateway.vi.md), bộ định tuyến, phản chiếu AirPlay hoặc HDMI | Không (ứng dụng/bộ định tuyến) / Linux |
| [TV không chạy Android (Samsung, LG)](tv-samsung-lg.vi.md) | Cáp HDMI, phản chiếu toàn màn hình, bộ định tuyến hoặc [cổng Linux cắm dây](home-gateway.vi.md) (chỉ số ít mẫu có proxy) | Có, hoặc bộ định tuyến / Linux |
| Mọi thiết bị trong nhà | Bộ định tuyến cùng máy chủ riêng, hoặc [cổng Linux cắm dây](home-gateway.vi.md) | Không (bộ định tuyến) / Linux |

Hướng dẫn ngắn theo từng thiết bị: [PlayStation](playstation.vi.md) · [Nintendo Switch](nintendo-switch.vi.md) · [Xbox](xbox.vi.md) · [Apple TV](apple-tv.vi.md) · [Android TV, Fire TV, Apple TV, Samsung và LG](android-tv.vi.md) · [VPN cho cả ngôi nhà](home-gateway.vi.md) · [Cách nào phù hợp với TV của tôi](tv-brands.vi.md) · [Fire TV Stick](fire-tv.vi.md) · [Samsung và LG](tv-samsung-lg.vi.md).

## PlayStation, Nintendo Switch, TV có cài đặt proxy (từ máy tính)

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download). Nhấn **Connect** (Kết nối).
2. Nhấn **All ways and settings → Connect a phone, a TV, a console or a router** (Tất cả cách và cài đặt → Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến), rồi chọn **TV and console** (TV và máy chơi game) và **Console, or a TV with a proxy setting** (Máy chơi game, hoặc TV có cài đặt proxy).
3. Nhấn **Show the address and the port** (Hiện địa chỉ và cổng). **Address** (Địa chỉ) và **Port** (Cổng) sẽ hiện trên trang đó (thường là cổng `8888`, `8080` hoặc `3128`). Trên Wi-Fi công cộng không có mật khẩu, ứng dụng sẽ hỏi trước vì có người lạ dùng chung mạng.
4. Trên máy chơi game hoặc TV, mở cài đặt mạng, chọn mạng gia đình của bạn, bật máy chủ proxy rồi nhập địa chỉ và cổng này. Để trống tên đăng nhập và mật khẩu.
5. Chạy kiểm tra Internet trên máy chơi game. Lần đầu có thể báo lỗi. Máy tính sẽ hỏi thiết bị đó có phải của bạn không: nhấn **Yes, allow** (Có, cho phép).
6. Chạy kiểm tra trên máy chơi game thêm một lần nữa.

Máy tính hiển thị **It works through this computer.** (Đang hoạt động qua máy tính này.) bên cạnh thiết bị. Tối đa 8 thiết bị dùng được cùng lúc, và quyền truy cập vẫn được lưu trên cùng mạng gia đình sau khi khởi động lại. Nhấn **Remove** (Xóa) bên cạnh thiết bị hoặc **Turn off for all** (Tắt cho tất cả) để dừng. Thiết bị chỉ truy cập được Internet, không truy cập được máy tính hay phần còn lại của mạng gia đình.

Khi đó cửa hàng, video và tệp tải xuống đi qua máy tính. Hầu hết trò chơi trực tuyến đi ngoài proxy: để chơi qua VPN bạn cần bộ định tuyến. Khi tắt máy tính, hãy tắt luôn proxy trên máy chơi game, nếu không máy sẽ mất mạng.

<a id="old-phone"></a>

## Điện thoại Android cũ hơn Android 10

1. Làm theo bước 1 đến 3 ở trên trên máy tính để lấy **Address** (Địa chỉ) và **Port** (Cổng).
2. Trên điện thoại, mở **Cài đặt → Wi-Fi** (hoặc **Mạng và Internet → Wi-Fi**). Chạm giữ mạng Wi-Fi gia đình của bạn, hoặc chạm biểu tượng cài đặt của mạng, rồi chọn **Sửa đổi mạng**.
3. Mở **Tùy chọn nâng cao**, đặt **Proxy** thành **Thủ công**, nhập **Địa chỉ** và **Cổng** từ máy tính rồi chạm **Lưu**.
4. Mở một trang web trong trình duyệt trên điện thoại. Lần đầu có thể báo lỗi. Trên máy tính, nhấn **Yes, allow** (Có, cho phép), rồi tải lại trang trên điện thoại.

Một số ứng dụng bỏ qua proxy Wi-Fi và đi ngoài máy tính. Khi tắt máy tính hoặc rời khỏi nhà, hãy đặt lại **Proxy** thành **Không có** trong cùng mục cài đặt Wi-Fi, nếu không điện thoại sẽ không có mạng trên Wi-Fi đó.

## Từ điện thoại Android

Trên Android TV, Google TV hoặc đầu TV, hãy cài Workbench VPN ngay trên TV. Với PlayStation, Switch, TV khác có mục proxy, hoặc máy tính bảng trên cùng mạng Wi-Fi hay điểm phát sóng của điện thoại, điện thoại có thể chia sẻ VPN của mình ([vì sao điểm phát sóng thông thường bỏ qua VPN](android-hotspot-vpn.vi.md)):

1. Kết nối Workbench VPN trên điện thoại qua một máy chủ. Chế độ trực tiếp không dùng máy chủ không thể chia sẻ.
2. Trên trang chính, chạm **Chia sẻ VPN cho TV** (hoặc mở **Thêm → Chia sẻ VPN**) rồi chạm **Bật chia sẻ**. **Địa chỉ** và **Cổng** sẽ hiện trên trang (thường là cổng `8899`).
3. Trên TV, máy chơi game hoặc máy tính bảng, mở cài đặt mạng, kết nối vào cùng mạng Wi-Fi hoặc điểm phát sóng, chọn proxy thủ công rồi nhập địa chỉ và cổng đó. Để trống tên đăng nhập và mật khẩu.
4. Khi thiết bị kết nối, điện thoại sẽ hỏi đó có phải thiết bị của bạn không. Chạm **Cho phép**. Thiết bị sẽ hiện dưới mục **Thiết bị được phép** và chỉ được phép trong phiên này.

Khi dùng cài đặt proxy trên TV hoặc máy chơi game, cửa hàng, video và tệp tải xuống đi qua điện thoại (chỉ TCP), còn trò chơi trực tuyến và các ứng dụng bỏ qua proxy thiết bị sẽ đi ngoài proxy. Việc chia sẻ tự dừng khi mất VPN hoặc Wi-Fi, và bạn có thể chạm **Ngắt kết nối** bên cạnh bất kỳ thiết bị được phép nào hoặc chạm **Tắt chia sẻ** bất cứ lúc nào. Sau đó, hãy tắt proxy trên TV hoặc máy chơi game để thiết bị có mạng lại.

## Chia sẻ VPN với bất kỳ thiết bị nào bằng mã QR

1. Trên điện thoại Android đang kết nối VPN qua máy chủ, mở **Chia sẻ VPN** rồi bật chia sẻ. Điện thoại sẽ hiện mã QR cùng địa chỉ và cổng cục bộ.
2. Trên thiết bị kia, kết nối vào cùng mạng Wi-Fi hoặc điểm phát sóng của điện thoại.
3. Trên điện thoại hoặc máy tính bảng, hướng camera vào mã QR. Một trang sẽ mở ra với các bước cho thiết bị này và các nút sao chép địa chỉ, cổng. Máy tính, TV hoặc máy chơi game không có camera: hãy nhập địa chỉ và cổng từ màn hình điện thoại.
   - **iPhone và iPad:** làm theo hướng dẫn cho **Cài đặt → Wi-Fi → i → Định cấu hình proxy → Tự động** bằng địa chỉ `/proxy.pac` hiện trên trang, hoặc đặt proxy thủ công.
   - **Điện thoại Android khác:** tải Workbench VPN trực tiếp từ điện thoại đầu tiên nếu cần, rồi chạm **Kết nối qua điện thoại này** để thêm điện thoại này làm máy chủ và kết nối. Cuộc gọi và trò chơi trực tuyến cũng hoạt động qua điện thoại đầu tiên khi máy chủ hiện tại của nó hỗ trợ UDP. Các bước đặt proxy Wi-Fi thủ công cũng được hiển thị.
   - **Windows, macOS và Linux:** dùng địa chỉ tập lệnh cài đặt tự động (`/proxy.pac`) trong cài đặt proxy của hệ thống, hoặc đặt proxy thủ công.
   - **ChromeOS, trình duyệt trên TV và máy chơi game:** nhập địa chỉ và cổng thủ công, để trống tên đăng nhập và mật khẩu.
4. Khi thiết bị kia thực sự dùng proxy, điện thoại đầu tiên sẽ hỏi đó có phải thiết bị của bạn không. Việc mở trang hướng dẫn hoặc `/proxy.pac` không kích hoạt câu hỏi này. Chạm **Cho phép** một lần cho phiên này.

Tệp `/proxy.pac` gửi các trang công cộng qua điện thoại mà không quay về kết nối trực tiếp, và chỉ giữ kết nối trực tiếp cho địa chỉ mạng gia đình. Qua proxy, trình duyệt, video và tệp tải xuống đi qua điện thoại, còn hầu hết trò chơi trực tuyến và một số ứng dụng bỏ qua proxy và đi ngoài proxy. Điện thoại Android khác có cài Workbench VPN sẽ gửi mọi ứng dụng qua điện thoại đầu tiên, kể cả cuộc gọi và trò chơi UDP khi máy chủ hỗ trợ UDP. Khi ngừng chia sẻ, hãy tắt proxy trên thiết bị kia để thiết bị có mạng lại.

## Apple TV, Samsung, LG hoặc Xbox

- **Xbox (Series X|S, One):** không có cài đặt proxy. Dùng điểm phát sóng di động của Windows với **Entire computer** (Toàn bộ máy tính), cáp Ethernet có chia sẻ kết nối Internet của Windows, hoặc bộ định tuyến. Xem [Xbox](xbox.vi.md).
- **Apple TV (tvOS):** các mẫu phổ thông không có mục proxy thủ công trong cài đặt Wi-Fi (chỉ có hồ sơ cấu hình qua MDM). Xem [Apple TV qua VPN](apple-tv.vi.md) để dùng ứng dụng App Store miễn phí (tvOS 17+), cổng gia đình Linux, phản chiếu AirPlay, HDMI hoặc bộ định tuyến.
- **Samsung (Tizen) và LG (webOS):** các mẫu phổ thông thường không có mục proxy (chỉ có IP và DNS). Kết nối máy tính bằng cáp HDMI và phản chiếu toàn màn hình.
- Nút truyền hoặc AirPlay bên trong trình phát video không giúp được: TV tự tải video và đi ngoài VPN. Thay vào đó hãy phản chiếu toàn màn hình (một số dịch vụ trả phí cấm phản chiếu).

## Dành cho người có kinh nghiệm: bộ định tuyến

Bộ định tuyến cần [máy chủ của riêng bạn](i-have-a-key.vi.md). Máy chủ miễn phí thường xuyên ngừng hoạt động, khi đó cả nhà sẽ mất mạng. Trong mục **All ways and settings → Connect a phone, a TV, a console or a router → Router** (Tất cả cách và cài đặt → Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến → Bộ định tuyến), ứng dụng tạo một tệp cho bộ định tuyến dùng WireGuard hoặc OpenClash và hướng dẫn cách dùng.

## Nếu không hoạt động

- **Điện thoại hoặc máy tính không hiện câu hỏi.** Máy chơi game phải ở trong cùng mạng gia đình. Mạng khách sẽ tách riêng các thiết bị. Nếu tường lửa máy tính hỏi về kết nối đến, hãy cho phép.
- **Trước đó dùng được rồi ngừng.** Bộ định tuyến có thể đã cấp địa chỉ khác cho máy tính hoặc điện thoại, hoặc điện thoại đã ngừng chia sẻ. Trang hướng dẫn hiển thị địa chỉ hiện tại: hãy nhập lại trên máy chơi game.
- **Không có mạng sau khi dừng.** Tắt proxy trong cài đặt mạng của máy chơi game hoặc TV.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
