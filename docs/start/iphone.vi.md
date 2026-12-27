---
layout: guide
lang: vi
title: "iPhone của bạn: một cách phù hợp"
description: "Trả lời tối đa ba câu hỏi ngắn để nhận một cách rõ ràng giúp mở các trang web bị chặn trên iPhone hoặc iPad, kèm từng bước cụ thể."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# iPhone của bạn: một cách phù hợp

[English](iphone.md)

Chúng tôi không có ứng dụng riêng trên App Store. Hãy thêm hồ sơ của chúng tôi vào ứng dụng sing-box miễn phí hoặc dùng VPN có sẵn trên thiết bị. Chúng tôi không chịu trách nhiệm về máy chủ của bên khác.

[sing-box · Cấu hình tùy chỉnh](iphone-auto-switch.vi.md) · [Không cần ứng dụng hay App Store](iphone-built-in-vpn.vi.md) · [Thêm Proxy Workbench vào Màn hình chính](iphone-home-screen.vi.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Về máy chủ miễn phí:</strong> người lạ vận hành chúng và thấy bạn mở những trang web nào. Đừng mở ngân hàng hay nhập mật khẩu qua máy chủ miễn phí.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Câu hỏi {done} / {total}" data-done-label="Cách phù hợp đã sẵn sàng" data-next-tpl="Thử {way}" data-announce-tpl="Cách được đề xuất: {way}" data-reset-announce="Đã xóa câu trả lời. Bắt đầu từ câu hỏi đầu tiên." markdown="1">
<section class="iphone-picker plate" aria-label="Chọn một cách cho iPhone của bạn" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Câu hỏi 1 / 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Bắt đầu lại</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Bạn có máy tính ở bên cạnh không?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Có</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Không</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Bạn có khóa hoặc máy chủ riêng không?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Có</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Không</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Tôi không biết đó là gì</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Bạn muốn mở gì?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Trang web trong trình duyệt</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Tất cả ứng dụng</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Chạm vào một câu trả lời ở trên để xem bước tiếp theo.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify với danh sách của chúng tôi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Phù hợp nhất với bạn</span></p>

## Hiddify với danh sách của chúng tôi chỉ bằng một chạm

Cách này dùng được cho mọi ứng dụng trên iPhone hoặc iPad, không cần máy tính. Bạn chỉ cần cài một ứng dụng miễn phí trên App Store rồi thêm danh sách máy chủ công khai của chúng tôi (được kiểm tra cứ 3 giờ một lần).

1. Cài đặt **Hiddify Proxy & VPN** từ [App Store](https://apps.apple.com/app/id6596777532), nhà phát triển Holistic Resilience. Ứng dụng miễn phí và cần iOS hoặc iPadOS 15.5 trở lên.
2. Mở Hiddify. Khi mở lần đầu, chọn quốc gia bạn đang ở trong mục **Region**, hoặc **Other** nếu không có quốc gia đó, rồi chạm **Start**.
3. Trên iPhone, chạm nút một chạm bên dưới để thêm toàn bộ danh sách máy chủ (hoặc mở [trang máy chủ](https://proxyworkbench.com/servers.vi.html) rồi chạm **Hiddify** ở hàng của bất kỳ quốc gia nào trừ quốc gia của bạn). Cho phép mở Hiddify.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Thêm danh sách của chúng tôi vào Hiddify</a></p>

4. Hiddify sẽ hỏi **Add profile?** Chạm **OK** rồi chờ danh sách được thêm vào.
5. Chạm nút tròn lớn **Tap to connect**. Hiddify sẽ tự chọn máy chủ nhanh nhất.
6. iPhone sẽ hỏi về cấu hình VPN: chạm **Cho phép**, sau đó nhập mật mã iPhone của bạn. Bạn chỉ cần làm việc này một lần.
7. Chờ thấy **Connected** rồi mở trang web hoặc ứng dụng bạn cần.

Nếu một trang web vẫn không mở được, có thể Hiddify đã chọn máy chủ ở chính quốc gia của bạn: chạm thẻ máy chủ bên dưới nút lớn rồi chọn máy chủ ở quốc gia khác.

Nếu liên kết một chạm không hoạt động, mở [trang máy chủ](https://proxyworkbench.com/servers.vi.html), chạm **Sao chép liên kết** (hoặc nhấn giữ và sao chép liên kết **bản phản chiếu** bên cạnh), rồi trong Hiddify chạm **+** ở góc trên bên phải và chọn **Clipboard**. Để cập nhật danh sách mới sau này, chạm nút có hai mũi tên trên thẻ hồ sơ. Ứng dụng Hiddify do người khác phát triển và dự án này không kiểm soát.

<div class="caution" role="note"><p>Người lạ vận hành các máy chủ miễn phí này và thấy bạn mở những trang web nào. Đừng nhập mật khẩu hay mở ngân hàng qua các máy chủ này.</p></div>

Xem thêm chi tiết: [VPN miễn phí trên iPhone không cần máy tính](iphone-without-computer.vi.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Không hoạt động?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Thử cách tiếp theo</button>
    <button type="button" class="station iphone-prev" hidden>Cách trước</button>
    <a class="iphone-alt-link" href="it-does-not-work.vi.html" hidden>Mở trang trợ giúp</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Phù hợp nhất với bạn</span></p>

## Karing (ứng dụng thứ hai khi Hiddify không hoạt động)

Hãy dùng **Karing** nếu không thấy Hiddify trong App Store, ứng dụng không kết nối được, hoặc bạn muốn dùng tự động hóa Phím tắt trên iPhone ở bên dưới. Karing miễn phí (nhà phát triển Supernova Nebula LLC, iOS hoặc iPadOS 15.0 trở lên).

1. Cài đặt [Karing](https://apps.apple.com/app/id6472431552) từ App Store.
2. Mở [trang máy chủ](https://proxyworkbench.com/servers.vi.html) trên iPhone rồi chạm **Sao chép liên kết** ở hàng quốc gia bạn muốn (tránh chọn quốc gia của bạn). Nếu GitHub không mở được, nhấn giữ vào liên kết **bản phản chiếu** bên cạnh để sao chép.
3. Mở Karing rồi chạm **Đồng ý và Tiếp tục** (Accept & Continue). Chọn ngôn ngữ của bạn rồi chạm **Tiếp theo** (Next) ở góc trên bên phải. Trong mục **Quốc gia hoặc Khu vực** (Country Or Region), chọn nơi bạn đang ở. Chạm **Tiếp theo**, rồi chạm **Xong** (Done) ở màn hình cuối mà không thay đổi gì thêm. Menu thêm danh sách sẽ tự mở ra.
4. Chạm **Nhập từ Clipboard** (Import From Clipboard) và cho phép dán nếu iPhone hỏi.
5. Trên màn hình **Thêm liên kết cấu hình** (Add Profile Link), địa chỉ đã được điền sẵn. Nếu ô **Ghi chú** (Remark) còn trống, hãy nhập một tên bất kỳ. Chạm dấu tích ở góc trên bên phải, chờ thấy **Đã thêm thành công** (Added successfully) rồi chạm **Đồng ý** (Ok).
6. Chạm mũi tên ở góc trên bên trái để về màn hình chính, sau đó chạm nút tròn có hình chiếc khiên màu đỏ ở bên dưới. Khi iPhone hỏi về cấu hình VPN, chạm **Cho phép** rồi nhập mật mã của bạn.
7. Khi chiếc khiên chuyển sang màu xanh lá, hãy mở trang web hoặc ứng dụng bạn cần.

Để tắt VPN, chạm lại vào cùng chiếc khiên đó. Karing tự động cập nhật danh sách cứ 12 giờ một lần. Để cập nhật thủ công, mở **Cấu hình của tôi** (My Profiles) rồi chạm biểu tượng đám mây có mũi tên. Hãy kiểm tra tên nhà phát triển trên App Store (Supernova Nebula LLC) để tránh cài nhầm ứng dụng giả mạo thu phí.

<div class="caution" role="note"><p>Người lạ vận hành các máy chủ miễn phí này và thấy bạn mở những trang web nào. Đừng nhập mật khẩu hay mở ngân hàng qua các máy chủ này.</p></div>

Xem thêm chi tiết: [VPN miễn phí trên iPhone không cần máy tính](iphone-without-computer.vi.md#nếu-không-có-hiddify-trong-app-store).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Không hoạt động?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Thử cách tiếp theo</button>
    <button type="button" class="station iphone-prev" hidden>Cách trước</button>
    <a class="iphone-alt-link" href="it-does-not-work.vi.html" hidden>Mở trang trợ giúp</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="khóa riêng của bạn" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Phù hợp nhất với bạn</span></p>

## Khóa hoặc máy chủ riêng của bạn

Nếu bạn đã có liên kết máy chủ (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) hoặc đường dẫn đăng ký `https://`, hãy thêm trực tiếp trên iPhone. Cách này không cần máy tính và vẫn hoạt động khi bạn ra khỏi nhà.

1. Sao chép toàn bộ dòng, từ ký tự đầu tiên đến ký tự cuối cùng.
2. Cài đặt **Hiddify Proxy & VPN** từ [App Store](https://apps.apple.com/app/id6596777532) (nhà phát triển Holistic Resilience). Nếu không có trong App Store của bạn, hãy cài [Karing](https://apps.apple.com/app/id6472431552) (nhà phát triển Supernova Nebula LLC).
3. Trong Hiddify, chạm **+** ở góc trên bên phải rồi chọn **Clipboard** (cho phép dán nếu được hỏi). Trong Karing, mở **Cấu hình của tôi** (My Profiles) hoặc menu thêm, chạm **Nhập từ Clipboard** (Import From Clipboard), nhập tên vào ô **Ghi chú** (Remark) nếu còn trống, rồi chạm dấu tích ở góc trên bên phải.
4. Chạm nút kết nối lớn (trong Karing là chiếc khiên tròn). Khi iPhone hỏi về cấu hình VPN, chạm **Cho phép** rồi nhập mật mã của bạn.
5. Mở trang web hoặc ứng dụng bạn cần.

**Có proxy trả phí kèm tên đăng nhập và mật khẩu, hoặc muốn máy tính tạo mã QR?** Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh, nên tên các nút được ghi bằng tiếng Anh kèm nghĩa trong ngoặc. Mở Proxy Workbench trên máy tính, chọn **Internet**, nhấn **I have my own proxy** (Tôi có proxy riêng), dán dòng đó vào rồi nhấn **Check and connect** (Kiểm tra và kết nối). Sau đó nhấn **All ways and settings** (Tất cả cách và cài đặt), **Connect a phone, a TV, a console or a router** (Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến), **iPhone và Apple TV** và **With my server** (Bằng máy chủ của tôi). Quét mã bằng camera iPhone rồi làm theo hướng dẫn trên trang.

Giữ bí mật liên kết của bạn: bất kỳ ai có liên kết đều dùng được máy chủ của bạn. Đơn vị lưu trữ hoặc người bán proxy sẽ thấy lưu lượng đi tới đâu. Hướng dẫn: [Kết nối máy chủ riêng](i-have-a-key.vi.md) · [Kết nối qua proxy riêng của tôi](own-proxy.vi.md) · [Thiết lập máy chủ riêng](own-server.vi.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Không hoạt động?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Thử cách tiếp theo</button>
    <button type="button" class="station iphone-prev" hidden>Cách trước</button>
    <a class="iphone-alt-link" href="it-does-not-work.vi.html" hidden>Mở trang trợ giúp</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="máy tính cùng Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Phù hợp nhất với bạn</span></p>

## Qua máy tính trong cùng mạng Wi-Fi (một mã QR)

Bạn không cần cài ứng dụng nào trên iPhone. Máy tính luôn bật và chia sẻ kết nối VPN cho Safari cùng hầu hết ứng dụng qua Wi-Fi tại nhà. Chưa có Proxy Workbench? [Tải xuống cho máy tính của bạn](https://proxyworkbench.com/download.vi.html). Chương trình trên máy tính hiển thị bằng tiếng Anh nên tên các nút kèm nghĩa tiếng Việt trong ngoặc.

1. Trên máy tính, mở Proxy Workbench, chọn **Internet**, nhấn **Connect** (Kết nối) và chờ thấy **You are connected** (Đã kết nối).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt), sau đó chọn **Connect a phone, a TV, a console or a router** (Kết nối điện thoại, TV, máy chơi game hoặc bộ định tuyến), **iPhone và Apple TV** và **Without apps, over this Wi-Fi** (Không cần ứng dụng, qua Wi-Fi này). Một mã QR sẽ xuất hiện.
3. Hướng camera iPhone vào mã QR rồi mở trang đó. Trên trang đó, chạm **Sao chép địa chỉ** (Copy the address).
4. Trên iPhone, mở **Cài đặt → Wi-Fi** rồi chạm vào chữ “i” bên cạnh mạng của bạn.
5. Ở dưới cùng, mở **Định cấu hình proxy**, chọn **Tự động**, dán địa chỉ vào ô **URL** rồi chạm **Lưu**.
6. Quay lại trang trên điện thoại rồi chạm **Kiểm tra** (Check).

**Cần biết:** cuộc gọi, trò chơi, email và một số ứng dụng nhắn tin đi vòng qua máy tính (Telegram có nút riêng trên cùng trang đó). Tối đa 8 thiết bị có thể kết nối cùng lúc. Nếu máy tính tắt hoặc mất kết nối khoảng một phút rưỡi, iPhone sẽ tự chuyển về mạng trực tiếp. **Khi dùng xong, hãy chuyển Định cấu hình proxy về Tắt** để các trang web không bị treo khi máy tính đã tắt.

<div class="caution" role="note"><p>Nếu máy tính dùng máy chủ miễn phí, người lạ vận hành chúng và thấy bạn mở những trang web nào. Đừng nhập mật khẩu hay mở ngân hàng qua các máy chủ này.</p></div>

Xem thêm chi tiết: [Kết nối iPhone: ba cách](phone-iphone.vi.md#2-không-cần-ứng-dụng-qua-wi-fi-này).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Không hoạt động?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Thử cách tiếp theo</button>
    <button type="button" class="station iphone-prev" hidden>Cách trước</button>
    <a class="iphone-alt-link" href="it-does-not-work.vi.html" hidden>Mở trang trợ giúp</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="cổng mạng tại nhà" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Phù hợp nhất với bạn</span></p>

## Cổng mạng tại nhà (tất cả ứng dụng, không cần cài ứng dụng trên iPhone)

Cách này dành cho máy tính Linux luôn bật tại nhà và nối với bộ định tuyến bằng cáp Ethernet (NAS, Raspberry Pi hoặc máy tính mini có Docker; xem [yêu cầu](home-gateway.vi.md#cách-này-có-hợp-với-tôi-không)). Wi-Fi trên máy tính Linux không dùng được, và Docker trên Windows hay Mac không thể cấp cho container một địa chỉ riêng trong mạng nhà bạn. Không cần cài gì trên iPhone, và toàn bộ lưu lượng IPv4 của mọi ứng dụng sẽ đi qua cổng mạng khi bạn dùng Wi-Fi tại nhà (hãy tắt IPv6 trong bộ định tuyến để lưu lượng không đi vòng qua).

1. Tải [compose.gateway.yml](../../compose.gateway.yml) vào một thư mục trên máy Linux của bạn.
2. Tạo tệp `.env` bên cạnh tệp đó bằng các giá trị từ lệnh `ip route` (đặt giá trị trong dấu nháy đơn):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Có khóa hoặc đăng ký riêng? Đặt vào `PW_VPN_KEY='...'` rồi xóa dòng `PW_VPN_STRANGERS`.
3. Khởi động container: `docker compose -f compose.gateway.yml up -d`.
4. Chờ cho đến khi lệnh `docker compose -f compose.gateway.yml ps` hiện `healthy`.
5. In ra các thông số chính xác cho iPhone của bạn:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Nếu bộ định tuyến cấp IPv6, hãy tắt IPv6 trong cài đặt bộ định tuyến trước, nếu không một phần lưu lượng sẽ đi vòng qua VPN.

6. Trên iPhone, mở **Cài đặt → Wi-Fi** rồi chạm vào chữ “i” bên cạnh mạng Wi-Fi nhà bạn. Mở **Định cấu hình IP**, chọn **Thủ công**, nhập **Địa chỉ IP**, **Mặt nạ mạng con** và **Bộ định tuyến** từ kết quả trên rồi chạm **Lưu**. Sau đó mở **Định cấu hình DNS**, chọn **Thủ công**, xóa các mục DNS cũ, thêm địa chỉ **DNS** từ kết quả trên rồi chạm **Lưu**.

Khi rời nhà hoặc muốn quay lại mạng bình thường, chuyển **Định cấu hình IP** và **Định cấu hình DNS** về lại **Tự động**. Nếu không có máy chủ VPN nào phản hồi, lưu lượng IPv4 sẽ dừng thay vì đi trực tiếp (khi đã tắt IPv6 trên bộ định tuyến, sẽ không có dữ liệu nào đi trực tiếp).

<div class="caution" role="note"><p>Khi dùng <code>PW_VPN_STRANGERS='yes'</code>, người lạ vận hành máy chủ và thấy bạn mở những trang web nào (ngân hàng, dịch vụ thanh toán, tài khoản người bán và dịch vụ nhà nước trong danh sách của chúng tôi đi trực tiếp, trừ khi bạn bật ẩn địa chỉ). Đừng nhập mật khẩu hay mở ngân hàng qua máy chủ miễn phí.</p></div>

Xem thêm chi tiết: [VPN cho cả nhà: máy chơi game, TV, iPhone](home-gateway.vi.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Không hoạt động?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Thử cách tiếp theo</button>
    <button type="button" class="station iphone-prev" hidden>Cách trước</button>
    <a class="iphone-alt-link" href="it-does-not-work.vi.html" hidden>Mở trang trợ giúp</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Tự động bật

Bạn có thể để iPhone tự bật VPN khi mở một ứng dụng đã chọn bằng ứng dụng **Phím tắt** (Shortcuts) của Apple và **Karing**. Hãy kết nối thủ công trong Karing ít nhất một lần trước để iOS lưu cấu hình VPN.

1. Mở ứng dụng **Phím tắt** trên iPhone rồi vào thẻ **Tự động hóa** ở dưới cùng.
2. Chạm **+** để tạo tự động hóa mới, rồi chọn **Ứng dụng**.
3. Chọn ứng dụng bạn muốn, giữ nguyên đánh dấu **Được mở**, chọn **Chạy ngay lập tức** rồi chạm **Tiếp**.
4. Chạm **Tự động hóa trống mới**, tìm **Karing**, thêm tác vụ bật tắt VPN của ứng dụng rồi gạt công tắc **ON** sang bật.
5. Chạm **Xong**. Từ giờ mỗi khi mở ứng dụng đó, Karing sẽ được yêu cầu kết nối. Để tắt VPN khi thoát ứng dụng, tạo tự động hóa thứ hai với **Được đóng** và gạt cùng công tắc đó sang tắt.

**Giữ kết nối mọi lúc (Kết nối theo yêu cầu):** Karing cũng hỗ trợ **Kết nối theo yêu cầu** (Connect On Demand) của iOS. Mở **Cài đặt → VPN**, chạm vào chữ “i” bên cạnh **Karing** rồi bật **Kết nối theo yêu cầu** (hoặc **Always keep connected** bên trong Karing).

**Về Hiddify:** Hiddify không có tác vụ trong Phím tắt iOS để bật VPN khi mở ứng dụng, vì đường hầm iOS của ứng dụng phải khởi động từ bên trong app (cài đặt của Hiddify chỉ có **Always-on VPN** để tự kết nối lại khi bị ngắt). Nếu bạn muốn VPN tự bật khi mở một ứng dụng cụ thể, hãy dùng **Karing**. Lưu ý rằng trên một số phiên bản iOS, nút bật tắt của Karing trong Phím tắt có thể không cập nhật trạng thái: nếu gặp tình trạng này, hãy chạm vào chiếc khiên bên trong Karing.

</section>

Thêm hướng dẫn cho iPhone: [cả năm ứng dụng miễn phí](iphone-apps.vi.md) · [iPhone cũ (iOS 12–14)](iphone-old.vi.md) · [tự động bật theo Wi-Fi hoặc ứng dụng](iphone-auto-vpn.vi.md) · [bỏ qua VPN cho một ứng dụng](iphone-exclude-app.vi.md) · [lỗi sau khi cập nhật iOS](iphone-after-update.vi.md) · [DNS mã hóa và proxy Wi-Fi](iphone-dns-proxy.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
