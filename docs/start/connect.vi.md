---
layout: guide
lang: vi
title: "Mở trang web bị chặn chỉ với một nút"
description: "Nhấn Kết nối. Ứng dụng tự tìm cách hoạt động, miễn phí và không cần tài khoản."
entrance: open
order: 1
---

# Mở trang web bị chặn chỉ với một nút

[English](connect.md)

Đây là VPN miễn phí cho máy tính của bạn. Bạn chỉ nhấn một nút, ứng dụng sẽ tìm cách hoạt động. Không cần tài khoản, không cần cài đặt gì thêm.

**Nút cần nhấn: Connect (Kết nối)**

## Cách làm

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **Connect** (Kết nối). Lần đầu, ứng dụng sẽ hỏi về máy chủ miễn phí. Người lạ vận hành chúng và thấy bạn mở trang web nào: xem web và video thì ổn, nhưng đừng dùng cho mật khẩu và ngân hàng. Nhấn **Got it, connect** (Đã hiểu, kết nối), hoặc **Only without other people’s servers** (Chỉ không dùng máy chủ của người khác) nếu không muốn dùng chúng.
3. Chờ, thường chưa đến một phút.
4. Khi thấy **You are connected** (Đã kết nối) hoặc **On, without a server** (Đang bật, không dùng máy chủ), hãy mở trang web trước đây không vào được.
5. Xong việc? Nhấn **Disconnect** (Ngắt kết nối).

![Ứng dụng đã kết nối: nút tròn lớn, quốc gia và tốc độ](../assets/screenshots/open/connected.webp)

> **Điều cần biết.** Khi ứng dụng kết nối qua proxy miễn phí hoặc cách không qua máy chủ, nhà mạng vẫn thấy bạn mở trang web nào.

## Nếu không hoạt động

- **“Not yet” (Chưa được).** Có Internet, nhưng mạng này đã chặn mọi cách ứng dụng tìm thấy. Nhấn **Try again** (Thử lại).
- **Vẫn chưa được.** Cứ để ứng dụng mở rồi chuyển sang Wi-Fi khác hoặc điểm phát sóng của điện thoại. Trong vòng một tiếng rưỡi, ứng dụng tự nhận ra mạng mới và tìm lại. Không thấy gì? Nhấn **Try again** (Thử lại).
- **“This network wants a sign-in or a payment first.” (Mạng này yêu cầu đăng nhập hoặc thanh toán trước.)** Mở bất kỳ trang web nào trên trình duyệt rồi hoàn tất bước đó. Việc tìm kiếm sẽ tự tiếp tục.
- **Không cách nào được.** Thử lại sau hoặc trên mạng khác: máy chủ miễn phí thường xuất hiện rồi mất đi. Nếu bạn đã mua proxy, hãy [kết nối qua proxy đó](own-proxy.vi.md).
- **Một trang web vẫn không mở được.** Nhấn **All ways and settings** (Tất cả cách và cài đặt), sau đó **Find out why a site does not open** (Tìm hiểu vì sao trang web không mở được), rồi [nhập địa chỉ trang](site-does-not-open.vi.md).
- **Một chương trình không đi qua VPN.** Bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md).
- **Ngân hàng không cho dùng.** Nhấn **Disconnect** (Ngắt kết nối) khi dùng ngân hàng, hoặc [cho ngân hàng đi ngoài VPN](whole-computer.vi.md#chỉ-một-số-trang-web).
- **Mất Internet sau khi ứng dụng bị thoát đột ngột.** Mở lại ứng dụng. [Xem thêm tại đây](it-does-not-work.vi.md#internet-mất-hoàn-toàn)

## Bạn còn làm gì được ở đây

- **Chọn quốc gia.** Nhấn **Country** (Quốc gia). Lúc đầu là **The fastest one** (Nhanh nhất). Khi đang kết nối, nhấn vào thẻ có tên quốc gia.
- **Không cần làm gì khi máy chủ ngừng hoạt động.** Ứng dụng tự chuyển sang máy chủ tiếp theo. Nếu không máy chủ hoặc proxy riêng nào của bạn trả lời, ứng dụng sẽ hỏi bạn trước khi chuyển sang máy chủ của người lạ. Cho đến khi bạn trả lời, không trang web nào mở được.
- **Đóng trang.** Kết nối vẫn giữ nguyên. Muốn ngắt kết nối, mở lại Proxy Workbench. Trên Mac, bạn cũng có thể dùng biểu tượng menu cạnh đồng hồ.
- **Khởi động lại máy tính.** Đánh dấu **Connect when the computer starts** (Kết nối khi máy tính khởi động) trong **All ways and settings → Choose which sites go through the connection** (Tất cả cách và cài đặt → Chọn trang web đi qua kết nối) để ứng dụng tự mở và kết nối lại. Nếu đang bật **Entire computer** (Toàn bộ máy tính), bạn cần tự nhấn **Connect** (Kết nối): hệ thống sẽ hỏi quyền mỗi lần.
- **Chỉ định các trang web bắt buộc phải mở được.** Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi **Set which sites must open** (Đặt trang web phải mở được) và **Which sites must open?** (Những trang nào phải mở được?). Nhập tối đa tám trang rồi nhấn **Save** (Lưu). Ứng dụng chỉ kết nối qua cách mở được tất cả các trang đó.
- **Luôn ẩn địa chỉ của bạn.** <a id="always-hide"></a>Một số cách mở trang web mà không qua máy chủ, khi đó trang web thấy địa chỉ thật của bạn. Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi **Choose which sites go through the connection** (Chọn trang web đi qua kết nối), đánh dấu **Always hide my address** (Luôn ẩn địa chỉ của tôi) rồi nhấn **Save** (Lưu). Ứng dụng sẽ bỏ qua các cách đó. Cuộc gọi trong trình duyệt và một số chương trình vẫn có thể đi ngoài VPN: hãy bật thêm [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md).

<a id="one-command"></a>

## Cài đặt bằng một lệnh

Hãy thoát Proxy Workbench trước. Để xem nội dung script trước khi chạy, chỉ chạy phần trước dấu `|`.

**macOS và Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 trở lên**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

Script chọn bản phát hành mới nhất cho máy tính của bạn và kiểm tra SHA-256 so với GitHub. Việc này không xác minh nhà phát hành. Trên Mac, tìm ứng dụng trong `~/Applications` và [đọc cảnh báo lần chạy đầu](../program/download-warnings.md). Linux sẽ có mục trong menu và `~/.local/bin/proxy-workbench`. Windows chạy trình cài đặt cho tài khoản của bạn.

- **Xem trước** bằng cách thay `| sh` thành `| PW_DRY_RUN=1 sh`. Trong PowerShell, chạy `$env:PW_DRY_RUN='1'` trước.
- **Chọn phiên bản** theo cách tương tự bằng `PW_VERSION` thay cho `PW_DRY_RUN` và một số phiên bản như `4.2.0` thay cho `1`.
- **Gỡ ứng dụng nhưng giữ dữ liệu** bằng cách thay `| sh` thành `| sh -s -- --uninstall`. Trong cửa sổ PowerShell mới, chạy `$env:PW_UNINSTALL='1'` rồi chạy lệnh Windows ở trên. Đóng cửa sổ đó để xóa thiết lập. Ứng dụng sẽ trả lại cài đặt của hệ thống trước. Nếu không làm được, ứng dụng sẽ ở lại và script báo [cách xử lý](remove-the-app.vi.md).

Trên Linux và macOS, script khởi động ứng dụng mới một lần trước khi báo thành công. Nếu hệ thống không chạy được, script sẽ nêu lý do và cách giúp. Lệnh này vẫn hoạt động sau khi ứng dụng đã [tự cập nhật](../program/auto-update.md). Tệp nào không phải từ script này hay bản phát hành của chúng tôi sẽ được giữ nguyên.

## Dành cho người có kinh nghiệm

- **Tor.** Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi **For experienced people** (Dành cho người có kinh nghiệm) và **Tor**. Nhấn **Download Tor** (Tải Tor) nếu ứng dụng đề nghị, rồi nhấn **Turn on** (Bật), quay lại trang đầu và nhấn **Connect** (Kết nối). Tor chậm, và nhà mạng có thể thấy bạn đang dùng Tor, nhưng không thấy bạn mở trang web nào.
- **Cloudflare WARP.** Thêm một cách miễn phí nữa qua công ty Cloudflare. Nhấn **All ways and settings** (Tất cả cách và cài đặt), rồi **For experienced people** (Dành cho người có kinh nghiệm) và **Cloudflare WARP**. Đánh dấu **I accept the Cloudflare terms** (Tôi đồng ý với điều khoản Cloudflare) rồi nhấn **Get a key** (Lấy khóa). Sau đó nhấn **Connect** (Kết nối) lại.
- **Xem thêm.** [Kết nối máy chủ riêng](i-have-a-key.vi.md) hoặc [chia sẻ Internet](help-relatives.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
