---
layout: guide
lang: vi
title: "VPN cho cả nhà: máy chơi game, TV, iPhone"
description: "Kết nối PlayStation, Xbox, Switch, Apple TV, TV hoặc điện thoại qua một container Docker Linux chỉ bằng cách đổi Gateway và DNS."
entrance: open
order: 34
---

# VPN cho cả nhà: máy chơi game, TV, iPhone

[English](home-gateway.md)

## Cách này có hợp với tôi không?

**Những gì bạn cần:**

- Một máy tính Linux luôn bật và nối với bộ định tuyến bằng **cáp Ethernet** (Raspberry Pi chạy hệ điều hành 64-bit, máy tính mini hoặc NAS chạy Docker với `macvlan`).
- Nhân Linux **4.11 trở lên**, `/dev/net/tun` và `nf_tables` (cần cho chế độ đóng mặc định). Nhiều mẫu NAS cũ, gồm nhiều mẫu Synology, bị mất `/dev/net/tun` sau khi khởi động lại hoặc chạy nhân 4.4 nên không đáp ứng yêu cầu. Hãy kiểm tra trên máy tính Linux trước:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  Phiên bản nhân phải từ `4.11` trở lên và cả hai đường dẫn phải tồn tại.
- Wi-Fi trên máy tính Linux không dùng được cho chế độ này (`macvlan` cần card mạng có dây), và Docker trên Windows hay Mac không thể cấp cho container địa chỉ riêng trong mạng nhà bạn.

**Khi nào cách khác tốt hơn:**

Nếu bạn không có máy tính Linux cắm dây luôn bật, hướng dẫn này không phù hợp với bạn. Xbox, Apple TV và hầu hết TV Samsung hoặc LG không có ô nhập proxy, nên dùng cổng mạng sẽ giúp lưu lượng đi qua VPN mà không cần đổi bộ định tuyến. Nếu không có máy chủ Linux, bạn có các cách khác:

- [Xbox](xbox.vi.md): điểm phát Wi-Fi trên Windows, cáp Ethernet từ máy tính Windows hoặc bộ định tuyến.
- [PlayStation](playstation.vi.md) và [Nintendo Switch](nintendo-switch.vi.md): proxy từ điện thoại Android hoặc máy tính.
- [Android TV và Google TV](android-tv.vi.md): cài Workbench VPN trực tiếp trên TV.
- Samsung, LG và Apple TV: cáp HDMI, phản chiếu toàn màn hình hoặc bộ định tuyến ([TV, máy chơi game hoặc bộ định tuyến](tv-console-router.vi.md)).

Bạn chạy một container trên máy tính Linux đó và chỉ đổi **IP**, **Gateway** (Cổng mặc định) và **DNS** trên thiết bị. Không cài gì lên máy chơi game hay TV, và bộ định tuyến vẫn giữ nguyên.

> **Giới hạn thẳng thắn:** máy chủ miễn phí thuộc về người lạ, và chủ sở hữu thấy nhà bạn mở những trang web nào (ngân hàng, dịch vụ thanh toán, tài khoản người bán và dịch vụ công [trong danh sách của chúng tôi](../vpn/finance-domain-sources.md) đi trực tiếp trừ khi bạn bật ẩn địa chỉ). Máy chủ miễn phí dùng được cho cửa hàng, video và tải xuống, **không** dùng tốt cho chơi game trực tuyến với bạn bè: chúng chậm khi chơi mạng và thường không truyền UDP. Để chơi game trực tuyến hoặc dùng hàng ngày ở nhà, [máy chủ riêng của bạn](i-have-a-key.vi.md) tốt hơn.

### Nếu bạn chỉ đổi được DNS

DNS cho thiết bị biết địa chỉ của trang web. Gateway quyết định đường đi. Ngay cả khi DNS trả về địa chỉ container, tên trang web ở đầu kết nối (SNI) vẫn có thể bị ẩn. Trình duyệt có thể yêu cầu nhiều trang qua một kết nối tới máy chủ dùng chung. Cổng mạng không đọc được tên trang bên trong yêu cầu đã mã hóa. Ứng dụng có DNS riêng vẫn có thể đi trực tiếp.

Ở đây không có chế độ chỉ dùng DNS. Nếu bạn đã đổi DNS, hãy khôi phục giá trị cũ. Bạn có thể [dùng bộ định tuyến với máy chủ riêng](home-router.vi.md). Với ứng dụng có ô proxy, tên người dùng và mật khẩu, xem [Home Assistant](home-assistant-vpn.vi.md).

### Nếu bạn dùng Starlink

Bạn cần cổng Ethernet trên bộ định tuyến hoặc bộ chuyển đổi tương thích. Nối máy tính bằng cáp. TV phải kết nối được tới máy tính trong cùng mạng nhà. Mạng khách bị cách ly có thể khiến TV không mở được trang kiểm tra. Dùng địa chỉ mạng của riêng bạn như hướng dẫn bên dưới. Giữ bộ định tuyến ở chế độ bình thường. Không cần bật Bypass hay mở cổng ra Internet.

## Cài đặt

1. Tải [compose.gateway.yml](../../compose.gateway.yml) vào một thư mục trên máy tính Linux cắm dây (Raspberry Pi, máy tính mini hoặc NAS tương thích).
2. Tạo tệp `.env` bên cạnh với card mạng có dây, mạng con ở nhà, địa chỉ bộ định tuyến và một địa chỉ trống cho container (ghi giá trị trong dấu nháy đơn):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Lệnh `ip route` trên máy tính này sẽ hiện các con số đó. Trong dòng `default via 192.168.1.1 dev eth0`, địa chỉ bộ định tuyến nằm sau `via` và tên card mạng nằm sau `dev`. `PW_NET_CARD` phải là giao diện Ethernet có dây nối với bộ định tuyến bằng cáp, không phải Wi-Fi. Với container, chọn một địa chỉ chưa ai dùng, tốt nhất gần cuối mạng con.

   Bạn có khóa hoặc gói thuê bao? Hãy ghi vào `PW_VPN_KEY='...'` rồi xóa dòng `PW_VPN_STRANGERS`.
3. Khởi động container: `docker compose -f compose.gateway.yml up -d`.
4. Chờ cho đến khi `docker compose -f compose.gateway.yml ps` hiện `healthy`.
5. In ra các con số chính xác và các bước cho từng thiết bị, cùng quốc gia và độ trễ của máy chủ đang dùng:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. Trên PlayStation, Xbox, Switch, Apple TV, TV (Android TV, Google TV, Samsung hoặc LG), iPhone, Android hoặc Windows, mở cài đặt mạng, chọn IP và DNS **Manual** (Thủ công) hoặc **Static** (Tĩnh), rồi nhập đủ bốn giá trị do lệnh trên hiển thị: địa chỉ IP thiết bị, mặt nạ mạng con (hoặc độ dài tiền tố), gateway (bộ định tuyến) và DNS. Trên iPhone, chạm **Save** (Lưu) trong **Configure IP** (Định cấu hình IP) trước, sau đó mở **Configure DNS** (Định cấu hình DNS), xóa các mục cũ, thêm địa chỉ DNS rồi chạm **Save** (Lưu).

## Các bước cho TV

Tên menu có thể hơi khác tùy mẫu và năm sản xuất. Nhập bốn con số do lệnh `steps` in ra (IP thiết bị, mặt nạ mạng con hoặc độ dài tiền tố, gateway và DNS). Cả **Gateway** lẫn **DNS** đều điền địa chỉ của container.

- **Android TV / Google TV:** nếu TV cho phép cài tệp APK, cài [Workbench VPN trực tiếp trên TV](android-tv.vi.md) đơn giản hơn và không cần máy tính Linux. Nếu muốn dùng cổng nhà thay thế, mở **Settings → Network & Internet → mạng Wi-Fi hoặc Ethernet của bạn → IP settings → Static** (Cài đặt → Mạng và Internet → cài đặt IP → Tĩnh). Nhập IP thiết bị, gateway, độ dài tiền tố (ví dụ `24`) và DNS 1.
- **Samsung (Tizen):** mở **Settings → General (hoặc Connection) → Network → Network Status → IP Settings** (Cài đặt → Tổng quát / Kết nối → Mạng → Trạng thái mạng → Cài đặt IP). Chuyển **IP setting** sang **Enter manually** (Nhập thủ công) (và **DNS setting** sang **Enter manually** nếu hiện riêng), rồi điền IP Address, Subnet Mask, Gateway và DNS Server.
- **LG (webOS):** mở **Settings (biểu tượng bánh răng) → All Settings → General → Network** (trên webOS cũ: **All Settings → Network**). Chọn **Wired Connection (Ethernet)** hoặc **Wi-Fi Connection → Other Wi-Fi Settings → Advanced Wi-Fi Settings → Edit**. Tắt **Set Automatically** (Đặt tự động), điền IP Address, Subnet Mask, Gateway và DNS Server rồi chọn **Connect** (Kết nối).
- **Roku:** không dùng được cổng mạng này. Phần [cài đặt mạng của Roku](https://support.roku.com/en-us/article/connect-to-wifi) chỉ hỏi kết nối có dây hay Wi-Fi, tên mạng và mật khẩu, không có ô gateway hay DNS. Hãy dùng bộ định tuyến với máy chủ riêng hoặc [điểm phát Wi-Fi Windows](tv-samsung-lg.vi.md#through-a-windows-computer).

## Máy chơi game của tôi có thực sự đi qua VPN không?

**Trên thiết bị có trình duyệt** (TV, điện thoại, máy tính), mở `http://` kèm địa chỉ container, chẳng hạn `http://192.168.1.250`. Sau vài giây, trang sẽ báo một trong các thông tin sau:

- *Thiết bị này đang đi qua VPN*, kèm quốc gia và độ trễ.
- *Thiết bị này không đi qua VPN*, và cần nhập gì.
- *Hiện không có máy chủ nào hoạt động*, và thiết bị đang bị chặn hay đi trực tiếp.

Trang này chỉ để xem. Không có nút nào cần nhấn, và trang chỉ mở cho các thiết bị được phép dùng container.

Dấu kiểm màu xanh “VPN is working” (VPN đang hoạt động) xuất hiện khi trình duyệt truy cập được trang nội bộ của cổng bằng cả địa chỉ lẫn tên, và cổng đang kết nối VPN. Điều này kiểm tra thiết lập trình duyệt. Nó không kiểm tra được mọi ứng dụng hay IPv6. Để chia sẻ kết quả, hãy cắt ảnh màn hình chỉ giữ ô có dấu kiểm và ba bước. Địa chỉ thiết bị sẽ nằm ngoài ảnh.

**Với máy chơi game không có trình duyệt**, hãy hỏi container xem từng thiết bị đã đi đường nào trong mười phút vừa qua:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

Địa chỉ của máy chơi game nằm trong cài đặt mạng của máy. Hãy mở cửa hàng trên máy rồi kiểm tra lại: thời gian ở cột **Through the VPN** (Qua VPN) phải mới cập nhật. **Refused** (Bị từ chối) cũng có thể do kết nối không mã hóa: với máy chủ miễn phí, container sẽ chặn lại vì chủ máy chủ có thể đọc nội dung đó. Danh sách chỉ lưu trong bộ nhớ container trong mười phút và không giữ tên trang web.

## Quy tắc khác nhau cho từng thiết bị

Mọi cài đặt đều ghi trong tệp `.env`. Mỗi thiết bị được gọi bằng địa chỉ IP, nhiều thiết bị cách nhau bằng dấu phẩy. Vì vậy hãy đặt cho thiết bị đó một **địa chỉ cố định**: nhập tay trên thiết bị hoặc giữ chỗ trên bộ định tuyến. Sau khi sửa, chạy `docker compose -f compose.gateway.yml up -d`.

<a id="the-tv-goes-on-when-the-vpn-drops"></a>

### TV vẫn vào mạng khi VPN mất kết nối

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Khi có máy chủ hoạt động, TV vẫn đi qua VPN như mọi thiết bị khác. Khi không có máy chủ nào chạy, TV sẽ vào mạng trực tiếp, còn các thiết bị khác vẫn bị chặn. Việc chuyển đổi mất tối đa khoảng một phút, và ngay khi có máy chủ hoạt động trở lại, TV lại đi qua máy chủ đó. Khi TV đi trực tiếp, các trang web thấy địa chỉ thật của bạn, và những gì bị chặn tại nơi bạn ở sẽ không mở được.

Thiết bị nào cũng nằm trong `PW_VPN_DEVICES` sẽ vẫn bị chặn: danh sách đó có nghĩa là “chỉ qua VPN”. Khi chính container bị tắt, không thiết bị nào dùng nó có Internet.

### Chế độ trẻ em

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Với các thiết bị này, container chặn các trang web người lớn: khoảng 48.000 tên miền từ [danh sách công khai của Steven Black](https://github.com/StevenBlack/hosts), cùng mọi tên miền phụ bên dưới. Container tải danh sách qua VPN và cập nhật mỗi tuần một lần. Nếu không cập nhật được, danh sách cũ vẫn có hiệu lực. Nếu chưa có danh sách nào, như lần chạy đầu tiên, các thiết bị này sẽ **không có Internet** cho tới khi tải xong.

**Đây là biện pháp hỗ trợ chứ không phải đảm bảo tuyệt đối.** Danh sách chỉ biết các tên miền có sẵn, nên trang web mới vẫn lọt qua, cũng như hình ảnh trong công cụ tìm kiếm, ứng dụng nhắn tin và mạng xã hội. Trẻ có thể vượt qua bằng mạng di động, VPN hoặc proxy khác trên thiết bị, đổi địa chỉ hoặc gateway trong cài đặt mạng, IPv6 vẫn bật trên bộ định tuyến, hoặc trình duyệt ẩn tên trang web. Container cũng không thể bật bộ lọc gia đình của dịch vụ DNS cho riêng một thiết bị vì nó dùng chung một DNS cho tất cả. Hãy bật thêm tính năng kiểm soát của phụ huynh trên điện thoại, máy chơi game hoặc TV.

### Giảm quảng cáo

```sh
PW_VPN_BLOCK_ADS='yes'
```

Với mọi thiết bị, container chặn tên miền quảng cáo và theo dõi, dùng chung danh sách với công tắc **Block ads and trackers** (Chặn quảng cáo và trình theo dõi) trong ứng dụng trên máy tính. Cách này hữu ích cho TV vì không cài được trình chặn quảng cáo. Quảng cáo đi từ cùng địa chỉ với video, chẳng hạn trên YouTube, vẫn sẽ hiện. Nếu một ứng dụng ngừng hoạt động, hãy xóa dòng này.

### Chơi game

```sh
PW_VPN_UDP='yes'
```

Chơi game và gọi thoại cần UDP, trong khi nhiều máy chủ miễn phí không hỗ trợ. Với cài đặt này, container thử tối đa tám máy chủ đang hoạt động sau khi kết nối và giữ lại máy chủ truyền được UDP có độ trễ thấp nhất. Việc này mất khoảng nửa phút và các tệp đang tải có thể bị ngắt giữa chừng. Nó không đổi máy chủ khi có người đang chơi. Lệnh `devices` và `steps` sẽ hiển thị độ trễ.

## Kiểm tra IPv6

Container chỉ xử lý IPv4. Nếu bộ định tuyến cấp IPv6, thiết bị vẫn giữ địa chỉ IPv6 và DNS IPv6 của bộ định tuyến, nên một phần lưu lượng sẽ đi thẳng qua bộ định tuyến mà bỏ qua VPN, ngay cả khi không có máy chủ VPN nào chạy.

- **Cách nhận biết:** thông tin mạng của thiết bị hiện địa chỉ IPv6 hoặc DNS IPv6 (địa chỉ dài có dấu hai chấm `:`), trang kiểm tra IP hiện địa chỉ hoặc quốc gia thường dùng thay vì quốc gia VPN, hoặc trang web vẫn mở khi không có máy chủ VPN nào phản hồi.
- **Cách sửa:** trước tiên hãy tắt IPv6 trong cài đặt bộ định tuyến (đa số TV, máy chơi game và điện thoại không có công tắc IPv6 riêng). Trên Windows bạn cũng có thể tắt **Internet Protocol Version 6 (TCP/IPv6)** trong thuộc tính card mạng.

## Khi máy chủ ngừng và cách quay về ban đầu

Container phải chạy liên tục trong suốt thời gian thiết bị sử dụng nó. Ở chế độ đóng mặc định, việc chặn có hiệu lực ngay từ lúc container khởi động (trừ một hoặc hai giây ngắn lúc container bật): khi không có máy chủ VPN nào phản hồi, lưu lượng **IPv4** từ các thiết bị đó sẽ dừng lại thay vì đi trực tiếp. Khi IPv6 đã tắt trên bộ định tuyến hoặc thiết bị, không có dữ liệu nào thoát ra trực tiếp.

Để đưa thiết bị về mạng bình thường, chuyển cài đặt IP và DNS lại sang **Automatic** (Tự động) (trên LG: bật lại **Set Automatically**).

Chỉ muốn TV tiếp tục vào mạng, hay tất cả? Xem [TV vẫn vào mạng khi VPN mất kết nối](#the-tv-goes-on-when-the-vpn-drops). `PW_VPN_WHEN_DOWN='direct'` cho phép mọi thiết bị đi trực tiếp.

Mọi cài đặt và cách hoạt động bên trong: [Triển khai bằng Docker](../automation/docker.md#home-gateway).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
