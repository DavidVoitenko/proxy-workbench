---
layout: guide
lang: vi
title: "Tiện ích trình duyệt với một nút"
description: "Cài tiện ích trong Chrome, Edge, Brave, Opera hoặc Firefox để chỉ đưa trình duyệt này qua proxy miễn phí đã kiểm tra, proxy riêng hoặc cổng cục bộ."
entrance: open
order: 12
---

# Tiện ích trình duyệt với một nút

[English](extension.md)

Tiện ích dành cho máy tính không cài đặt được phần mềm. Nó chỉ đổi địa chỉ cho trình duyệt này và không cần quyền quản trị.

**Nút cần nhấn: Kết nối**

## Tải tệp nén

- Cho Chrome, Edge, Brave và Opera: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Cho Firefox 109 trở lên: [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip)

Tiện ích chưa có trên cửa hàng của các trình duyệt nên bạn cần nạp thủ công. Không cần Python hay chương trình nào khác. Nếu không tải được, hãy lấy cùng các tệp đó [từ GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Cài đặt trong Chrome, Edge, Brave và Opera

1. Giải nén vào một thư mục cố định, chẳng hạn trong thư mục Tài liệu. Trình duyệt đọc tiện ích từ đó, nên đừng xóa hoặc di chuyển thư mục.
2. Mở trang tiện ích: `chrome://extensions`, `edge://extensions`, `brave://extensions` hoặc `opera://extensions`.
3. Bật **Chế độ nhà phát triển** (Developer mode).
4. Nhấp **Tải tiện ích đã giải nén** (Load unpacked) rồi chọn thư mục chứa `manifest.json`.
5. Ghim Proxy Workbench lên thanh công cụ.

Phiên bản mới không tự cập nhật. Hãy tải lại tệp nén, thay các tệp trong cùng thư mục rồi nhấp mũi tên tròn trên thẻ tiện ích.

### Các trình duyệt máy tính khác

| Trình duyệt | Bạn cần gì |
| --- | --- |
| Edge | Tệp nén Chrome, chế độ nhà phát triển tại `edge://extensions`. |
| Opera | Tệp nén Chrome, `opera://extensions`. Kiểm tra quyền truy cập vào các trang bạn cần. Công cụ VPN hoặc proxy tích hợp có thể chặn quyền điều khiển proxy. |
| Brave | Tệp nén Chrome, `brave://extensions`. Kiểm tra xem tiện ích nào đang điều khiển proxy. |
| Yandex Browser | Thử tệp nén Chrome tại `browser://extensions` nếu trình duyệt cho phép nạp thư mục. |
| Vivaldi | Tệp nén Chrome, `vivaldi://extensions`. |
| Safari | Không tệp nén nào dùng được. Safari cần bản dựng riêng với cách điều khiển mạng khác và chữ ký Apple. |

Các trình duyệt nhân Chrome cần Manifest V3 và quyền điều khiển proxy. Đăng nhập bằng mật khẩu cần Chrome 108 hoặc trình duyệt tương thích có `webRequestAuthProvider`. Hãy giữ nguyên các thiết lập bảo vệ của trình duyệt và quản trị viên nếu chúng chặn việc này.

## Cài đặt trong Firefox

1. Giải nén vào một thư mục.
2. Mở `about:debugging#/runtime/this-firefox`.
3. Nhấp **Load Temporary Add-on** (Tải tiện ích tạm thời) rồi chọn `manifest.json` trong thư mục đó.

Firefox chỉ giữ tiện ích nạp theo cách này cho đến khi bạn đóng trình duyệt. Sau mỗi lần mở lại, hãy nạp lại `manifest.json`. Điều này sẽ tiếp diễn cho đến khi tiện ích có mặt trên cửa hàng.

## Cách sử dụng

1. Nhấp biểu tượng tiện ích và chọn nguồn:
   - **Miễn phí, đã kiểm tra**: proxy HTTP và SOCKS5 được GitHub Actions kiểm tra mỗi ba giờ cho dự án này, kèm máy chủ dự phòng.
   - **Proxy của tôi**: máy chủ, cổng, cùng tên đăng nhập và mật khẩu (không bắt buộc). Với proxy có đăng nhập, hãy nhấp **Cho phép đăng nhập proxy**.
   - **Cổng**: Proxy Workbench đang chạy trên máy tính này (mặc định `127.0.0.1:8899`).
2. Với proxy miễn phí, chọn **Quốc gia** (mặc định **Nhanh nhất**) rồi nhấp **Kết nối**.
3. Trước lần dùng proxy miễn phí đầu tiên, tiện ích hiện cảnh báo. Hãy đọc rồi nhấp **Đã hiểu, kết nối**.
4. Tiện ích kiểm tra lần lượt tối đa 12 địa chỉ, mỗi địa chỉ chờ tối đa 6 giây, và hiện tiến độ: **Đang kiểm tra proxy 3/12**.
5. Khi biểu tượng hiện **ON**, hãy mở trang web của bạn. Khi dùng xong, nhấp **Ngắt kết nối**.

## Trang web nào đi qua proxy

Mặc định là **Mọi trang web**. Địa chỉ localhost, địa chỉ riêng và các mục trong **Không dùng proxy** đi trực tiếp. Quy tắc tên miền bao gồm cả tên miền phụ.

**Khi bạn chọn một trang, danh sách hoặc thẻ, lưu lượng khác đi trực tiếp và không được proxy này bảo vệ.** Hình ảnh và video có thể dùng tên miền khác. Bước kiểm tra kết nối vẫn đi qua proxy. Trong Chrome, điều này bao gồm mọi yêu cầu HTTPS tới `www.gstatic.com` vì trình duyệt ẩn đường dẫn trang.

1. Mở một trang web thông thường rồi nhấp biểu tượng tiện ích. Chọn **Chỉ trang này** để đưa tên miền đang hiển thị đi qua proxy trên mọi thẻ. Trong Chrome, quyền `activeTab` cho phép tiện ích đọc địa chỉ trang hiện tại khi bạn mở cửa sổ tiện ích.
2. Trong Firefox, **Chỉ thẻ này** đi theo điều hướng trong chính thẻ đó. Các thẻ khác và yêu cầu không có ID thẻ sẽ đi trực tiếp.
3. Kiểm tra lại lựa chọn, nhấp **Kết nối** rồi tải lại trang. Nhấp lại mục đã chọn trước khi kết nối để hủy chọn. **Ngắt kết nối** sẽ khôi phục cài đặt trình duyệt trước đó. Đóng thẻ đang chọn cũng sẽ ngắt proxy.
4. Với danh sách đã lưu, mở **Cài đặt → Chỉ trang web trong danh sách**. Chọn **Video**, **AI**, **Mạng xã hội** hoặc từng dịch vụ riêng lẻ. Thêm tên miền của bạn, mỗi dòng một tên miền, rồi nhấp **Lưu**. Thay đổi có hiệu lực ở lần kết nối tiếp theo. Để quay về bình thường, chọn **Mọi trang web** rồi kiểm tra lại các ngoại lệ.

## Chuyển quy tắc từ SwitchyOmega hoặc ZeroOmega

1. Trong tiện ích cũ, chọn "Import/Export -> Make backup". Giữ riêng tư tệp này.
2. Trong Proxy Workbench, chọn **Cài đặt → Nhập quy tắc** rồi chọn tệp `.bak` (JSON schema 2) hoặc danh sách AutoProxy dạng UTF-8 hoặc Base64. Giới hạn là 1 MiB, 256 hồ sơ và 4096 quy tắc tính cả danh sách hiện có.
3. Xem lại chế độ đề xuất, tên miền qua proxy và các ngoại lệ. Mục bị bỏ qua sẽ hiện số dòng hoặc số hồ sơ/quy tắc như `#2/3`. Hỗ trợ tên miền đơn giản gồm `*.example.org`, `||example.org^` và ngoại lệ như `@@||example.org^`. Tên miền từ các hồ sơ khác nhau đều dùng chung một proxy đã chọn. Đường dẫn, mẫu phức tạp, máy chủ, mật khẩu, gói đăng ký và script sẽ không được nhập.
4. Nhấp **Thêm vào danh sách**, kiểm tra lại các ô rồi nhấp **Lưu**. Thêm tên miền qua proxy sẽ chọn **Chỉ trang web trong danh sách**. Các mục có sẵn vẫn giữ nguyên. Nhấp **Hủy** trong phần xem trước để giữ nguyên mọi thứ. Sau khi lưu, hãy xóa các dòng đã thêm và khôi phục chế độ cũ để hoàn tác.

## Dùng proxy của Workbench trong Omega

Hãy sao lưu Omega trước. Trong chương trình máy tính, xem địa chỉ và cổng của cổng HTTP đang chạy. Trong SwitchyOmega hoặc ZeroOmega, tạo hồ sơ "Proxy", nhập HTTP, `127.0.0.1` cùng cổng đó, áp dụng thay đổi rồi chọn hồ sơ. Chỉ nên để một tiện ích điều khiển proxy.

Với ZeroOmega, bạn có thể [tải hồ sơ cổng](../gateway/omega-profile.md#download-from-desktop) tại mục "Gateway -> Developer tools -> ZeroOmega". Chọn giữ lại cài đặt hiện có, xem lại thay đổi rồi nạp tệp mới bằng "Import/Export -> Restore from file". Khôi phục sẽ ghi đè cài đặt. Để quay lại, khôi phục bản sao lưu gốc rồi chọn hồ sơ trước đó.

## Mật khẩu proxy trong Chrome

Trong **Proxy của tôi**, chọn HTTP rồi nhập máy chủ, cổng, tên đăng nhập và mật khẩu. Nhấp **Cho phép đăng nhập proxy**. Quyền truy cập mọi trang web cho phép trình duyệt chuyển yêu cầu đăng nhập proxy cho bất kỳ đích nào. Tiện ích chỉ phản hồi cho đúng máy chủ và cổng proxy đã chọn, một lần mỗi yêu cầu. Hãy kiểm tra lại thông tin nếu bị từ chối. Chrome không hỗ trợ cách đăng nhập này cho SOCKS5.

Hồ sơ trình duyệt lưu các thông tin này. Để giữ mật khẩu trong chương trình máy tính, hãy dùng **Cổng** với một cổng cục bộ riêng không cần mật khẩu. Hãy đóng cổng đó đối với các thiết bị khác.

## Trang web thấy gì

Mở **Trang web thấy gì** để xem múi giờ và ngôn ngữ của trình duyệt. Tiện ích không thay đổi chúng. **Kiểm tra IP và WebRTC** liên hệ tới `api64.ipify.org`. Dịch vụ này thấy IP của yêu cầu từ trang tiện ích. Ở chế độ trang, danh sách hoặc thẻ, yêu cầu này có thể đi trực tiếp nên trang bạn chọn có thể thấy địa chỉ khác.

Kiểm tra WebRTC tìm địa chỉ cục bộ mà không cần máy chủ bên ngoài. Trình duyệt có thể hiện tên `.local` hoặc ẩn địa chỉ. Kết quả trống không đảm bảo được bảo vệ. **Giới hạn WebRTC khi kết nối** điều khiển cài đặt trình duyệt cho mọi thẻ. Bỏ đánh dấu ô này để gỡ hạn chế của tiện ích.

## Những điều cần biết

- **Chỉ trình duyệt này.** Tiện ích không đổi cài đặt cả máy tính và không phải VPN hệ thống. Các chương trình khác đi trực tiếp.
- **Máy chủ của người lạ.** Proxy miễn phí thuộc về người lạ. Chủ máy chủ thấy bạn mở trang web nào. Đừng nhập mật khẩu hoặc mở ngân hàng qua chúng.
- **Chỉ HTTPS.** Chỉ `https://` và `wss://` đi qua proxy miễn phí. Các trang `http://` thường trên trang đã chọn sẽ bị chặn.
- **WebRTC.** Khi đã đánh dấu ô, tiện ích đặt `webRTCIPHandlingPolicy` thành `disable_non_proxied_udp` nếu trình duyệt cho phép. Nếu chính sách trình duyệt chặn cài đặt này, WebRTC vẫn có thể làm lộ địa chỉ thật của bạn.
- **Nhãn quốc gia.** Tệp `proxies.txt` thuần không ghi quốc gia trên từng dòng. Khi dữ liệu mô tả chỉ có số lượng theo từng quốc gia, tiện ích sẽ ghi rõ điều đó.
- **Lưu trữ cục bộ.** Cài đặt và quy tắc nằm trong trình duyệt. Danh sách và kiểm tra có dùng dịch vụ bên ngoài.

## Nếu không hoạt động

- **Không bật được chế độ nhà phát triển.** Người quản lý máy tính đã cấm tính năng này, nên không nạp được tiện ích ở đó.
- **Không tìm thấy proxy hoạt động.** Tiện ích đã thử tối đa 12 địa chỉ và tắt proxy. Hãy thử quốc gia khác, nhấp **Tải lại danh sách**, hoặc thử lại sau.
- **Không tải được danh sách proxy từ GitHub hoặc máy chủ dự phòng.** Mạng này chặn GitHub và các máy chủ dự phòng. Hãy dùng **Proxy của tôi** hoặc **Cổng**.
- **Proxy ngừng hoạt động khi đang dùng.** Với proxy miễn phí, tiện ích thử địa chỉ tiếp theo và cập nhật biểu tượng (`...` khi đang tìm, `ON` khi đã kết nối, `X` khi lỗi). Proxy riêng và cổng cục bộ không bao giờ chuyển sang máy chủ của người lạ.
- **Ngân hàng hoặc trang cục bộ lỗi.** Thêm tên miền của trang đó vào **Không dùng proxy** rồi nhấp **Lưu**.
- **Proxy riêng có mật khẩu không chạy.** Kiểm tra tên đăng nhập và mật khẩu rồi nhấp **Cho phép đăng nhập proxy**.
- **Bạn cần VPN cho cả máy tính.** Hãy dùng chương trình máy tính Proxy Workbench: [Mở trang web bị chặn chỉ với một nút](connect.vi.md).

## Tự dựng tiện ích

Các tệp nén được tạo từ thư mục [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Nếu muốn tự dựng, hãy lấy mã nguồn và chạy lệnh sau với Python 3.11 trở lên. Nếu tệp nén chưa có các nút mới, hãy dựng từ mã nguồn hiện tại.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
