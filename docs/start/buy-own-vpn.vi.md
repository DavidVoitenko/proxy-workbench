---
layout: guide
lang: vi
title: "VPN an toàn của riêng bạn: nên mua gì và ở đâu"
description: "Chọn máy chủ nào, giá bao nhiêu, cách thanh toán và cần nhấn gì sau đó. Giá từ các nhà cung cấp kèm ngày kiểm tra và liên kết."
entrance: expert
order: 29
---

# VPN an toàn của riêng bạn: nên mua gì và ở đâu

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Bạn cần phiên bản mới hơn 3.3.3.** Số phiên bản nằm ở cuối trang ứng dụng. Nếu [danh sách bản phát hành](https://github.com/DavidVoitenko/proxy-workbench/releases) chưa có bản mới hơn, các nút này chưa có trong ứng dụng.
<!-- {% endcomment %} -->

Bạn thuê một máy chủ nhỏ, và Proxy Workbench biến nó thành VPN dành riêng cho bạn. Tiền thuê khoảng 2 đến 7 đô la hoặc euro mỗi tháng, còn ứng dụng thì miễn phí. Bạn không cần dùng cửa sổ lệnh (terminal) trên máy tính. Bạn chỉ có thể phải dán một hoặc hai lệnh có sẵn vào cửa sổ điều khiển (console) của máy chủ trên trang nhà cung cấp.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

**Nút cần nhấn: A safe VPN of your own** (VPN an toàn của riêng bạn). Nút này nằm ở trang **Tools** (Công cụ) và trong **Internet → All ways and settings** (Tất cả cách và cài đặt).

## Bạn có cần mua riêng không

| | Máy chủ miễn phí | Máy chủ riêng của bạn | VPN trả phí có sẵn |
| --- | --- | --- | --- |
| Giá | 0 | khoảng $2–7 hoặc €2–7 một tháng | tùy người bán |
| Cài đặt | một nút bấm | đặt thuê ở công ty lưu trữ và ba bước trong ứng dụng | thường cần ứng dụng và tài khoản của họ |
| Ai thấy bạn mở trang web nào | chủ máy chủ, một người lạ | công ty lưu trữ có thể thấy máy chủ kết nối tới những địa chỉ nào | công ty cung cấp; những gì họ ghi lại do chính họ công bố |
| Còn ai khác dùng chung địa chỉ | bất kỳ ai | chỉ mình bạn và người bạn cấp khóa | các khách hàng khác |
| Số quốc gia | nhiều, nhưng không phải lúc nào cũng có | mỗi máy chủ một quốc gia | thường rất nhiều |
| Chuyện gì có thể xảy ra | máy chủ biến mất bất cứ ngày nào | địa chỉ bị chặn và bạn cần địa chỉ mới | các trang web nhận ra địa chỉ dùng chung và từ chối |

Chưa chắc chắn? Hãy bắt đầu với nút **Connect** (Kết nối) miễn phí. Máy chủ miễn phí không dành cho mật khẩu, ngân hàng hay công việc: với những việc đó, bạn cần máy chủ riêng hoặc công ty mà bạn tin tưởng.

Máy chủ riêng không giúp bạn vô hình hoàn toàn. Công ty lưu trữ biết ai thanh toán. Trang web bạn đăng nhập biết bạn là ai. Địa chỉ luôn cố định và chỉ mình bạn dùng, nên các trang web có thể nhận ra bạn qua địa chỉ đó.

## Nên mua gì

Nó được gọi là VPS hoặc “máy chủ ảo”. Khi đặt mua, hãy chọn:

- **Bộ nhớ (RAM):** 1 GB là đủ, 512 MB vẫn dùng được. Không cần trả tiền cho mức cao hơn.
- **Hệ điều hành:** Ubuntu hoặc Debian thuần. Đừng chọn bản cài sẵn phần mềm (WordPress, LEMP, Plesk): máy chủ web trong đó chiếm mất cổng mà VPN cần. Ở Amazon Lightsail, đó là thẻ **OS Only**.
- **Địa chỉ:** có IPv4 riêng. Các gói rẻ nhất đôi khi chỉ có IPv6: không dùng được.
- **Lưu lượng (traffic):** 500 GB mỗi tháng thường đủ cho một người. Video độ nét cao tốn vài gigabyte mỗi giờ. Một số nhà cung cấp tính gộp cả lưu lượng nhận và gửi: khi đó bạn chỉ còn một nửa của 1 TB. Hãy xem điều gì xảy ra khi vượt mức: nơi thì giảm tốc độ, nơi thì thu thêm tiền. Ở Amazon Lightsail, mỗi gigabyte vượt mức có giá từ $0.09, nên 100 GB sẽ đắt hơn cả tiền máy chủ.
- **Kỳ hạn:** trả theo giờ hoặc từng tháng một. Đừng trả cả năm một lần.
- **Khóa SSH:** dán dòng chữ lấy từ ứng dụng. Nút **Create a key for the server** (Tạo khóa cho máy chủ) sẽ tạo dòng đó.

Bạn không cần bảng điều khiển (control panel), sao lưu tự động, giấy phép bản quyền hay địa chỉ thứ hai.

## Chọn quốc gia nào

- **Càng gần càng nhanh.** Quốc gia láng giềng thường tốt hơn ở châu lục khác.
- **Các trang bạn cần phải mở được ở đó.** Dịch vụ AI và video không hoạt động ở mọi quốc gia.
- **Bạn muốn ẩn quốc gia của mình?** Chọn máy chủ ở một quốc gia khác.
- **Luật pháp mỗi nơi mỗi khác.** Hãy kiểm tra quy định ở nơi bạn sống và nơi đặt máy chủ. Bạn chịu trách nhiệm cho những gì đi qua máy chủ của mình.

Một số trang web, đôi khi cả ngân hàng, nhận diện địa chỉ của trung tâm dữ liệu và từ chối ngay cả khi đó là máy chủ riêng của bạn. Vì vậy hãy thuê theo giờ hoặc một tháng trước rồi mở thử các trang bạn cần.

## Cách thanh toán và những gì họ yêu cầu

- Đa số nhà cung cấp nhận thẻ ngân hàng và PayPal. Không phải nơi nào cũng nhận tiền điện tử.
- Thẻ ngân hàng của bạn có thể bị từ chối khi thanh toán quốc tế. Hãy xem trước khi nhập thông tin: trang web của nhà cung cấp có ghi rõ các phương thức thanh toán.
- Thẻ ảo và thẻ trả trước đôi khi bị từ chối.
- Khách hàng mới có thể phải xác nhận số điện thoại hoặc giấy tờ tùy thân. Hãy nhập thông tin thật: đơn hàng dùng thông tin giả hoặc của người khác có thể bị hủy.
- Tắt VPN và proxy khi đặt mua. Một số nhà cung cấp yêu cầu điều này.

## Cách dùng thử tiết kiệm

1. Chọn thanh toán theo giờ. Một máy chủ dùng một buổi tối chỉ tốn vài xu.
2. Cài đặt rồi mở thử các trang bạn cần.
3. Không phù hợp? Hãy **xóa** (Delete) máy chủ trên trang nhà cung cấp. Máy chủ chỉ tắt nguồn vẫn bị tính tiền.

Không có gói trả theo giờ? Hãy đọc xem họ có hoàn tiền không rồi mua thử một tháng.

## Các nhà cung cấp máy chủ

**Chúng tôi không nhận tiền từ việc này và không đặc biệt khuyên dùng bên nào.** Các liên kết là liên kết thường và không mang lại hoa hồng cho chúng tôi. Danh sách xếp theo thứ tự bảng chữ cái.

Bảng dưới gồm các nhà cung cấp uy tín đáp ứng tất cả tiêu chí sau vào ngày kiểm tra:

- giá ghi công khai trên trang của họ, xem được không cần tài khoản;
- có gói tối đa $7 hoặc €7 một tháng (chưa thuế), tối thiểu 512 MB RAM, có Ubuntu hoặc Debian và có IPv4 riêng;
- đây là giá trả theo từng tháng, không kèm cam kết cả năm;
- trang web của họ nêu rõ các phương thức thanh toán.

Không có trong bảng không có nghĩa là kém. Chúng tôi chỉ đọc thông tin trên trang web và không mua hàng từ các đơn vị này.

<!-- sellers: day -->

Chúng tôi đọc giá và điều khoản trên trang của các nhà cung cấp vào ngày 23 tháng 12 năm 2026. Thông tin có thể đã thay đổi: hãy xem lại trang của nhà cung cấp trước khi thanh toán.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Nhà cung cấp | Gói nhỏ nhất phù hợp | Vị trí | Thanh toán | Yêu cầu | Cách dùng thử |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), Mỹ [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB RAM, lưu lượng 1 TB. **$5** một tháng, $0.0075 một giờ | Mỹ, Canada, 7 nước châu Âu, Ấn Độ, Indonesia, Nhật Bản, Singapore, Úc, Brazil | Thẻ, PayPal, Google Pay | Số điện thoại: mã xác nhận gửi qua SMS | Theo giờ. Số dư còn lại được hoàn theo yêu cầu: hoàn toàn bộ nếu đóng tài khoản trong 7 ngày đầu, sau đó trừ $5 |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), Mỹ [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB RAM, lưu lượng 1 TB (gộp cả nhận và gửi). **$5** một tháng, $0.0067 một giờ. Gói $3.50 không có IPv4 nên không phù hợp | Mỹ, Canada, 6 nước châu Âu, 8 nơi ở châu Á và Úc, Brazil | Hầu hết thẻ tín dụng | Số điện thoại có mã xác nhận, địa chỉ, phương thức thanh toán | Theo giờ. AWS tặng khách hàng mới tới $200 tín dụng |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Đức [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB RAM, lưu lượng không giới hạn cố định, áp dụng “fair use”. **€6.40** một tháng. Cộng thêm €2 một lần nếu trả từng tháng; thuế tùy quốc gia | Châu Âu, châu Mỹ, châu Á, Úc | Thẻ, PayPal. Với euro có thêm chuyển khoản ngân hàng và Skrill. Không nhận tiền điện tử | Không tìm thấy trên các trang đã đọc | Khách hàng cá nhân có thể hủy trong 14 ngày đầu |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), Mỹ [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB RAM, lưu lượng 500 GB. **$4** một tháng, $0.00595 một giờ | Mỹ, Canada, Hà Lan, Đức, Anh, Ấn Độ, Singapore, Úc | Thẻ, PayPal, Google Pay, Apple Pay, Alipay; stablecoin không áp dụng cho mọi người. Không nhận thẻ ảo hoặc trả trước | Phương thức thanh toán. PayPal: thanh toán kiểm tra $5 | Tính theo giây. Không hoàn tiền |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Đức [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB RAM, lưu lượng 20 TB, ở Singapore 500 GB. **€5.49** một tháng, €0.0088 một giờ. Có IPv4, chưa VAT, ở Phần Lan. Ở Đức €6.49, ở Singapore €7.99. Các gói dòng Cost-Optimized ghi “not available” vào ngày kiểm tra | Đức, Phần Lan, Singapore; ở Mỹ giá cao hơn | Thẻ, PayPal, ghi nợ SEPA, chuyển khoản ngân hàng. Không nhận Apple Pay, không nhận tiền điện tử | Có thể yêu cầu hộ chiếu hoặc thẻ căn cước, hoặc trả trước bằng thẻ của bạn. Yêu cầu đăng ký không bật VPN | Theo giờ |
| [IONOS](https://www.ionos.com/servers/vps-usa), Đức [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB RAM, lưu lượng không giới hạn. **$6** một tháng. Trên trang cho Mỹ; có thể cộng thêm thuế | Mỹ, Anh, Đức, Tây Ban Nha | Visa, Mastercard, American Express, Discover, PayPal (trang cho Mỹ) | Không tìm thấy trên các trang đã đọc | Hoàn tiền trong 30 ngày. Hủy lúc nào cũng được |
| [Kamatera](https://www.kamatera.com/pricing/), Mỹ và Israel [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB RAM, lưu lượng 5 TB. **$4** một tháng | Mỹ, Canada, 7 nước châu Âu, Israel, Hồng Kông, Nhật Bản, Singapore, Úc | Thẻ đứng tên chủ tài khoản. PayPal sau lần thanh toán đầu bằng thẻ | Thẻ có xác thực ngân hàng (3-D Secure). Nếu không có, đặt cọc $10 | Miễn phí 30 ngày cho một máy chủ, tối đa 1 TB lưu lượng; cần thẻ. Phải xóa máy chủ trước hạn, nếu không sẽ tự tính tiền. Không hoàn tiền tháng hiện tại |
| [LunaNode](https://www.lunanode.com/pricing), Canada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB RAM, lưu lượng 1 TB. **$3.50** một tháng, $0.00486 một giờ | Canada (Toronto) | Thẻ, PayPal, Bitcoin | Yêu cầu đăng ký không bật VPN hoặc proxy. Được dùng VPN cá nhân, cấm VPN công khai | Theo giờ, trả trước. Số dư còn lại được hoàn theo yêu cầu |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), Pháp [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB RAM, lưu lượng không giới hạn, ở châu Á 500 GB. **€4.49** một tháng. Khi trả theo tháng, chưa VAT, trên trang Ireland. Giá €3.81 trên trang là cho người cam kết 12 tháng (liên kết 6 là bảng giá công khai). Ngày kiểm tra gói này tạm hết hàng | Châu Âu, Mỹ, Ấn Độ, Singapore, Úc | Thẻ, PayPal | Có thể duyệt đơn thủ công và yêu cầu giấy tờ | Khách hàng cá nhân có thể hủy trong 14 ngày đầu; tính tiền những ngày đã dùng |
| [Vultr](https://www.vultr.com/pricing/), Mỹ [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB RAM, lưu lượng 1 TB. **$5** một tháng, $0.007 một giờ. Gói 512 MB có IPv4 giá $3.50, chỉ gần New York. Gói $2.50 không có IPv4. Số liệu lấy từ danh sách gói công khai (liên kết 2): trang giá không mở được khi kiểm tra | 31 thành phố trên sáu châu lục | Thẻ, PayPal, Alipay, UnionPay, tiền điện tử qua BitPay | Email và phương thức thanh toán | Theo giờ. Không hoàn tiền |
| [Webdock](https://webdock.io/en/pricing), Đan Mạch [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB RAM, lưu lượng ra 1 TB. **€2.15** một tháng | Đan Mạch | Thẻ, PayPal | Không tìm thấy trên các trang đã đọc | Kỳ hạn ngắn nhất một tháng. Không hoàn tiền |

<!-- /sellers: servers -->

Các con số bên cạnh tên dẫn tới các trang khác mà chúng tôi đã đọc thông tin này.

**Tên người dùng (user name).** Ứng dụng sẽ hỏi tên này. Trang web của các nhà cung cấp ghi:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` hoặc `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. Cửa sổ điều khiển trên trang hỏi mật khẩu: chọn **Rescue → Reset Root Password** để lấy mật khẩu
- LunaNode: `ubuntu` hoặc `debian`
- OVHcloud: `ubuntu` hoặc `debian`
- Vultr: `root`
- Webdock: trên máy chủ trống bạn tự tạo người dùng trong bảng điều khiển (**Shell Users**): gắn khóa cho nó và bật **Passwordless Sudo**. `admin` chỉ có trên bản cài kèm máy chủ web, không phù hợp

<!-- /sellers: logins -->

Với các bên khác, xem trong email thông tin máy chủ. Phần lớn là `root`.

## Dấu hiệu nhà cung cấp không đáng tin

- Giá thấp hơn hẳn mọi nơi trong bảng, hoặc quảng cáo “trọn đời chỉ trả một lần”.
- Trang web không có tên công ty, địa chỉ hay quy định hoàn tiền.
- Chỉ nhận tiền điện tử hoặc chuyển khoản cho cá nhân.
- Hứa hẹn “ẩn danh tuyệt đối”, “cho phép mọi thứ” hoặc “không bao giờ bị chặn”.
- Bán sẵn khóa hoặc “máy chủ VPN đã cấu hình sẵn” thay vì máy chủ trống: người bán vẫn giữ quyền truy cập.
- Hỏi mật khẩu email hoặc tệp khóa riêng của bạn. Công ty lưu trữ uy tín chỉ cần dòng chữ bắt đầu bằng `ssh-ed25519`.

## Sau khi mua xong: ba bước

1. **Mua.** Trong ứng dụng, mở **All ways and settings → A safe VPN of your own** (Tất cả cách và cài đặt → VPN an toàn của riêng bạn) rồi nhấn **Create a key for the server** (Tạo khóa cho máy chủ). Sao chép dòng đó vào ô “SSH key” khi đặt mua. Đã có máy chủ sẵn, hoặc không thấy ô đó? Hãy sao chép lệnh và dán vào cửa sổ điều khiển (console) của máy chủ trên trang nhà cung cấp.
2. **Dán địa chỉ.** Địa chỉ có dạng `203.0.113.5`, nằm trong bảng điều khiển hoặc email thông báo. Kiểm tra tên người dùng.
3. **Thiết lập.** Ứng dụng cho biết những gì sẽ thay đổi trên máy chủ và dấu vân tay (fingerprint) của máy chủ. Đối chiếu dấu vân tay với thông tin trên trang nhà cung cấp. Không thấy ở đó? Ngay bên cạnh có lệnh giúp hiển thị nó trong cửa sổ điều khiển của máy chủ. Trùng khớp? Nhấn **Set up the server** (Thiết lập máy chủ), sau đó nhấn **Connect** (Kết nối).

Trên điện thoại: sau khi thiết lập xong, nhấn **Show the code to a phone** (Hiện mã cho điện thoại) rồi hướng máy ảnh vào đó. Xem thêm: [Android](phone-android.vi.md), [iPhone](phone-iphone.vi.md).

## Nếu không hoạt động

- **“The server did not let the app in.”** (Máy chủ không cho ứng dụng đăng nhập.) Kiểm tra tên người dùng và khóa. Nhấn **Create a key for the server** (Tạo khóa cho máy chủ) lần nữa: vẫn là cùng một khóa. Dán lệnh vào cửa sổ điều khiển của máy chủ. Tên nhập trong ứng dụng phải giống tên bạn dùng để đăng nhập vào cửa sổ điều khiển.
- **Cửa sổ điều khiển hỏi mật khẩu.** Mật khẩu nằm trong bảng điều khiển hoặc email thông báo, và thường có thể đặt lại ở đó. Không dán được chữ vào cửa sổ điều khiển? Hãy gõ tay lệnh đó.
- **“The server is set up, but it does not answer from here.”** (Máy chủ đã được thiết lập nhưng không phản hồi từ đây.) Trang nhà cung cấp có tường lửa riêng. Hãy mở các cổng mà ứng dụng đã nêu. Amazon Lightsail ban đầu chỉ mở cổng 22 và 80 cho Ubuntu và Debian.
- **“This server does not fit”** (Máy chủ này không phù hợp) hoặc **“Another program on the server already holds a port.”** (Một chương trình khác trên máy chủ đã chiếm cổng.) Hãy cài lại Ubuntu hoặc Debian thuần trong bảng điều khiển. Mọi dữ liệu cũ trên máy chủ sẽ bị xóa sạch.
- **Trang web bạn cần từ chối kết nối.** Thử quốc gia khác hoặc nhà cung cấp khác. Với dịch vụ AI có [công cụ kiểm tra riêng](ai-services.vi.md).
- **Bạn không còn cần nữa.** Hãy xóa máy chủ trên trang nhà cung cấp, nếu không sẽ tiếp tục bị tính tiền.

Câu hỏi khác: [Thiết lập máy chủ riêng của bạn](own-server.vi.md).

## Để giữ an toàn

- **Cập nhật hệ thống mỗi tháng một lần.** Ứng dụng không tự làm việc này. Trong cửa sổ điều khiển của máy chủ, gõ `sudo -i`, sau đó `apt update && apt upgrade`, rồi khởi động lại máy chủ trong bảng điều khiển.
- **Bảo vệ tài khoản ở công ty lưu trữ.** Ai vào được tài khoản đó là nắm luôn máy chủ. Dùng mật khẩu không dùng ở nơi nào khác và bật xác thực hai bước.
- **Đừng đưa tệp khóa hay mật khẩu máy chủ cho bất kỳ ai.** Chỉ cần gửi mã hoặc liên kết từ ứng dụng cho bạn bè. Bạn sẽ phải chịu trách nhiệm về những gì bạn bè làm qua máy chủ của bạn.

## Nếu bạn cần proxy chứ không phải VPN

Proxy chỉ đổi địa chỉ cho một chương trình hoặc một hồ sơ trình duyệt. Nó không mã hóa toàn bộ dữ liệu của máy tính. Người bán sẽ thấy bạn mở những trang web nào qua nó. Hãy mua proxy có tên đăng nhập và mật khẩu: nếu không, bất kỳ ai biết địa chỉ đều có thể dùng chùa.

| Loại | Đó là gì | Dùng cho | Giá hợp lý |
| --- | --- | --- | --- |
| Trung tâm dữ liệu (data centre) | địa chỉ của máy chủ | nhanh và rẻ: kiểm tra giá, chạy tập lệnh, các trang không chặn gắt | khoảng $0.5–2.5 mỗi tháng cho một địa chỉ riêng; khoảng $3 cho một trăm địa chỉ dùng chung |
| Dân cư (residential) | địa chỉ mạng gia đình | các trang từ chối trung tâm dữ liệu | khoảng $1–8 mỗi gigabyte |
| Di động (mobile) | địa chỉ mạng di động | các trang chặn gắt nhất; với việc khác thường lãng phí | từ $2 mỗi gigabyte hoặc khoảng $10 mỗi ngày cho một địa chỉ |

Proxy dùng chung rẻ hơn nhưng có thể đã bị chặn vì người khác. Proxy dân cư tính theo gigabyte: xem video qua đó rất tốn tiền. Hãy hỏi người bán xem địa chỉ dân cư lấy từ đâu và chủ nhà có đồng ý hay không.

### Các nhà cung cấp proxy

Tiêu chí chọn vẫn như cũ: có giá công khai không cần tài khoản, đơn hàng đầu nhỏ không cần gọi điện hay ký hợp đồng, ghi rõ phương thức thanh toán. Các bên chỉ bán cho doanh nghiệp không có ở đây. **Chúng tôi không nhận tiền từ việc này và không đặc biệt khuyên dùng bên nào.**

<!-- sellers: proxies -->

| Nhà cung cấp | Trung tâm dữ liệu | Dân cư | Di động | Thanh toán | Yêu cầu | Cách dùng thử |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | $0.50 mỗi GB | $1 mỗi GB | $2 mỗi GB | Thẻ, Google Pay, Apple Pay, Alipay; tiền điện tử sau khi xác minh danh tính | Giấy tờ tùy thân nếu trả bằng tiền điện tử | Đơn đầu $5, các đơn sau từ $50. Hứa hoàn tiền trong 7 ngày cho đơn đầu; không hoàn tiền điện tử |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 địa chỉ dùng chung giá $3.50 mỗi tháng | $4 mỗi GB | $8 mỗi GB; $4 khi giảm giá ngày kiểm tra | Thẻ, PayPal, Google Pay, Apple Pay, Alipay, tiền điện tử (không cho mọi loại) | Không tìm thấy trên các trang đã đọc | Miễn phí 3 ngày và 100 MB, nhưng sau đó gói tự động bắt đầu tính phí. Hoàn tiền trong 14 ngày nếu dùng tối đa 20% |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 địa chỉ riêng giá $9 cho 30 ngày | $7.35 mỗi GB | $10.11 mỗi ngày hoặc $130 cho 30 ngày cho một địa chỉ | Thẻ, PayPal, Google Pay, Apple Pay, Alipay, tiền điện tử | Với PayPal: xác minh danh tính | Proxy dân cư: hoàn tiền trong 24 giờ nếu không hoạt động và dùng tối đa 100 MB. Không hoàn tiền điện tử |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | $1 một địa chỉ mỗi tháng | $5 mỗi GB | $7.50 mỗi GB | Thẻ, PayPal, Google Pay, Apple Pay. Không nhận tiền điện tử | Ai cũng phải điền biểu mẫu: tên công ty, liên hệ, mục đích dùng. Nhà cung cấp ghi họ từ chối ít nhất một phần tư số yêu cầu | Gói nhỏ nhất $15 mỗi tháng, không hoàn tiền. Chỉ có dùng thử miễn phí theo yêu cầu |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | từ $0.49 một địa chỉ; thời hạn ghi trong đơn | $3.50 mỗi GB | từ $10 một địa chỉ; thời hạn ghi trong đơn | Thẻ, PayPal, tiền điện tử | Không tìm thấy trên các trang đã đọc | Hoàn tiền hoặc đổi proxy khác trong 24 giờ nếu không hoạt động |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | $2.50 một địa chỉ ở Mỹ mỗi tháng, từ 5 địa chỉ | $3.50 mỗi GB | từ $250 mỗi tháng | Thẻ, PayPal. Không nhận tiền điện tử | Không tìm thấy trên các trang đã đọc | Dùng thử miễn phí không cần thẻ. Trung tâm dữ liệu: hoàn tiền trong 2 ngày |
| [Webshare](https://www.webshare.io/pricing) | 100 địa chỉ dùng chung giá $2.99 mỗi tháng | $3.50 mỗi GB | không tìm thấy | Thẻ; Google Pay và Apple Pay trên điện thoại | Không tìm thấy trên các trang đã đọc | Miễn phí 10 địa chỉ dùng chung và 1 GB mỗi tháng không cần thẻ. Hoàn tiền trong 2 ngày nếu dùng ít lưu lượng |

<!-- /sellers: proxies -->

Chúng tôi không đoán mò: “không tìm thấy” nghĩa là các trang đã đọc không ghi giá đó. Có thể cộng thêm thuế.

### Kiểm tra trước khi đặt đơn lớn

1. Mua gói nhỏ nhất trước: một địa chỉ, một gigabyte hoặc một ngày.
2. Trên máy tính, nhấn **I have my own proxy** (Tôi có proxy riêng). Trên Android, mở **Thêm → Proxy của tôi**. Dán dòng của người bán rồi nhấn **Kiểm tra và kết nối**.
3. Trên trang [Tốc độ và độ sạch](../vpn/speed-and-cleanliness.md), xem quốc gia, tốc độ và các danh sách có liệt kê địa chỉ này.
4. Mở trang web bạn cần. Dùng ổn một hai ngày rồi hẵng mua thêm.

Không hoạt động? Hãy viết cho người bán ngay lập tức: thường bạn chỉ có một hoặc hai ngày để yêu cầu hoàn tiền.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
