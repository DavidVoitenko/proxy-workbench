---
layout: guide
lang: vi
title: "Mức độ an toàn ra sao?"
description: "Ai thấy bạn mở những trang web nào, việc gì dùng được qua máy chủ của người lạ và việc gì không nên, cùng cách xử lý nếu bạn lỡ nhập mật khẩu."
entrance: open
order: 4
---

# Mức độ an toàn ra sao?

[English](is-it-safe.md)

Máy chủ của người lạ dùng tốt cho trang web và video. Đừng dùng nó cho mật khẩu, ngân hàng, công việc hay tài liệu cá nhân.

Người lạ vận hành các máy chủ và proxy miễn phí. Chúng tôi không biết họ và không thể bảo đảm cho họ. Ứng dụng lấy địa chỉ từ các danh sách công khai trên internet. Không ai biết vì sao một người mở máy chủ cho mọi người dùng: thậm chí một proxy có thể bị mở do nhầm lẫn.

## Ai thấy gì

<!-- who-sees -->

| Cách | Ai thấy bạn mở những trang web nào | Phù hợp cho | Không phù hợp cho |
| --- | --- | --- | --- |
| **Máy chủ miễn phí** | Chủ máy chủ, một người lạ. Chủ máy chủ cũng thấy địa chỉ của bạn. | Trang web và video không cần đăng nhập | Mật khẩu, ngân hàng, công việc, tài liệu, torrent |
| **Proxy miễn phí** | Chủ proxy, một người lạ, cũng thấy địa chỉ của bạn. Nhà mạng của bạn cũng thấy: kết nối tới proxy thường không được mã hóa. | Trang công khai và xem trang web hiển thị thế nào từ quốc gia khác | Mật khẩu, ngân hàng, công việc, tài liệu, torrent |
| **Proxy hoặc VPN trả phí** | Người bán, cũng thấy địa chỉ của bạn và thường biết ai đã trả tiền. Với proxy không mã hóa, nhà mạng cũng thấy. | Những gì bạn tin tưởng giao cho người bán | Ngân hàng và tài liệu, trừ khi bạn chắc chắn tin tưởng người bán |
| [**Máy chủ riêng của bạn**](own-server.vi.md) | Đơn vị lưu trữ thấy lưu lượng của máy chủ đi tới đâu và thường biết ai trả tiền. Không có người lạ. | Tài khoản, email và việc hằng ngày. Ngân hàng có thể từ chối địa chỉ của máy chủ. | Chia sẻ cho người lạ: mọi việc họ làm sẽ trông như chính bạn làm |
| **Không dùng máy chủ** | Nhà mạng của bạn, như bình thường. | Mọi việc trên internet bình thường, kể cả ngân hàng | Ẩn địa chỉ: các trang web thấy địa chỉ của bạn |

Một khóa do ai đó đăng công khai trong nhóm chat hoặc kênh cũng là máy chủ miễn phí: người lạ vận hành nó. Ứng dụng không phân biệt được khóa đó với khóa của riêng bạn và sẽ xem nó như khóa của bạn.

Khóa WARP miễn phí thì khác: ở đó Cloudflare, một công ty, đóng vai trò chủ máy chủ và cũng thấy địa chỉ của bạn.

Vì sao không nên dùng torrent: mọi người cùng chia sẻ tệp đều thấy địa chỉ máy chủ, và chủ máy chủ sẽ nhận khiếu nại. Phần mềm torrent cũng có thể đi vòng qua kết nối và làm lộ địa chỉ thật của bạn.

## Những gì bảo vệ bạn

- **Mã hóa trang web: `https://`.** Khi có mã hóa, chủ máy chủ chỉ thấy tên trang web, không thấy bạn đọc hay nhập gì. Trang bị trình duyệt báo “Không bảo mật” có thể bị đọc và chỉnh sửa. Nếu trình duyệt cảnh báo về chứng chỉ, hãy đóng trang ngay.
- **Kiểm tra chứng chỉ.** Trước khi kết nối, ứng dụng mở một trang web thật qua máy chủ và kiểm tra chứng chỉ của trang. Máy chủ tráo chứng chỉ sẽ không được dùng.
- **Trang không mã hóa.** Ứng dụng không cho các trang `http://` thường đi qua máy chủ và proxy miễn phí mà nó tìm được, vì chủ máy chủ có thể đọc và sửa nội dung. Trên điện thoại, bạn có thể cho phép tạm thời đến khi ngắt kết nối: **Thêm → Dành cho người có kinh nghiệm → Hiện được bảo vệ những gì**. Qua khóa bạn tự thêm thì các trang đó vẫn mở được.
- **Hai máy chủ.** Kết nối có thể đi qua hai máy chủ nối tiếp nhau. Máy chủ thứ nhất thấy địa chỉ của bạn nhưng không thấy trang web, máy chủ thứ hai thấy trang web nhưng không thấy địa chỉ của bạn. Cách này chậm hơn. Nó không giúp ích nếu cả hai thuộc cùng một người hoặc máy chủ thứ hai là proxy không mã hóa. Ngoài ra còn có chế độ **Kín** (Sealed), trên máy tính tại **All ways and settings** (Tất cả cách và cài đặt) → **Protection: usual, sealed, double or Tor** (Bảo vệ: thường, kín hoặc kép), trên Android tại **Thêm → Bảo vệ**: máy chủ có Cloudflare WARP phía sau, nên chủ máy chủ không thấy trang web của bạn và Cloudflare không thấy địa chỉ của bạn. [Xem thêm chi tiết](../vpn/double-protection.md)

## Những gì ứng dụng không thể làm

- Biết ai vận hành máy chủ miễn phí và họ ghi lại gì. Việc kiểm tra chỉ cho biết máy chủ hoạt động, không chứng minh rằng bạn có thể tin cậy nó.
- Kiểm tra mọi trang web. Một máy chủ có thể giả mạo trang không được kiểm tra, khi đó chỉ trình duyệt cảnh báo bạn.
- Trông chừng proxy mà bạn đã sao chép sang chương trình khác. Các bước kiểm tra này không hoạt động ở đó.
- Ẩn bạn khỏi trang web bạn đã đăng nhập tài khoản.
- Bảo vệ bạn khỏi vi-rút trong tệp hoặc trang web giả mạo.
- Giấu nhà mạng biết rằng bạn đang dùng VPN.

## Nếu bạn lỡ nhập thông tin qua máy chủ của người lạ

1. Ngắt kết nối ngay. Làm các bước còn lại trên mạng bình thường của bạn. Nếu trang web không mở được ở đó, hãy dùng máy chủ riêng hoặc VPN bạn tin tưởng.
2. Đổi mật khẩu trên trang đó và ở mọi nơi khác bạn dùng chung mật khẩu đó.
3. Bật xác minh hai bước: mật khẩu và mã xác nhận.
4. Trong cài đặt tài khoản, đăng xuất tất cả thiết bị khác.
5. Nếu bạn nhập thông tin thẻ, hãy gọi ngân hàng theo số in trên thẻ.

Nếu địa chỉ trang web là đúng và trình duyệt không báo “Không bảo mật” hay cảnh báo chứng chỉ, nhiều khả năng không ai thấy mật khẩu. Tuy vậy bạn vẫn nên đổi mật khẩu.

## Phần trách nhiệm của bạn

- **Pháp luật.** Quy định về VPN và proxy khác nhau tùy quốc gia. Hãy tìm hiểu luật nơi bạn ở: bạn chịu trách nhiệm về cách dùng ứng dụng ([VPN có hợp pháp ở nơi bạn sống không?](is-vpn-legal.vi.md)).
- **Ở nơi làm việc.** Giấy phép của chúng tôi cho phép dùng thương mại và nội bộ; hãy hỏi quản trị viên CNTT trước ([Có thể dùng ở nơi làm việc không?](use-at-work.vi.md)).
- **Không tài khoản, không quảng cáo.** Ứng dụng không có quảng cáo và không yêu cầu đăng ký hay giấy tờ ([VPN không cần đăng ký, quảng cáo hay giấy tờ](no-account-no-ads.vi.md)).
- **Máy chủ của người khác.** Không tấn công, gửi rác, xâm nhập hay tải tệp khổng lồ qua chúng. Người khác cũng dùng các máy chủ đó.
- **Không bảo hành.** Ứng dụng miễn phí và không kèm bảo hành theo giấy phép: [bản cho máy tính](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) và [bản cho Android](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Trang này không phải tư vấn pháp lý. [Điều khoản sử dụng](../terms.md)

## Tìm mục này ở đâu trong ứng dụng

- **Trên máy tính:** (chương trình hiển thị bằng tiếng Anh) **Internet → All ways and settings** (Tất cả cách và cài đặt) → **How safe is it?** (Mức độ an toàn ra sao?). Liên kết tương tự cũng có trong hộp hỏi trước khi dùng máy chủ miễn phí và bên dưới danh sách proxy.
- **Trên điện thoại Android:** **Thêm → Trợ giúp → Mức độ an toàn ra sao?**

## Nếu việc có VPN trên điện thoại gây rủi ro cho bạn

Trên Android, mở **Thêm → Ứng dụng kín đáo**:

- **Tên và biểu tượng khác.** Chọn Máy tính, Ghi chú, Thời tiết hoặc Đồng hồ cho màn hình chính và Android TV. Thông báo trở nên trung tính và bị ẩn trên màn hình khóa. Nút cài đặt nhanh và tiện ích trên màn hình chính cũng trung tính, hoặc bạn có thể xóa chúng. Android vẫn hiện tên thật trong cài đặt Android, biểu tượng VPN trên thanh trạng thái khi đang kết nối và thông báo hệ thống bắt buộc.
- **Khóa ứng dụng.** Yêu cầu vân tay, khuôn mặt, mã PIN hoặc hình vẽ của điện thoại khi mở ứng dụng, ngay lập tức hoặc sau 1 hay 5 phút chạy nền. Các trang không bao giờ xuất hiện trong danh sách ứng dụng gần đây. Kết nối, nút cài đặt nhanh và các nút trên thông báo vẫn hoạt động để bạn luôn có thể tắt kết nối.
- **Xóa tất cả.** Sau một lần xác nhận, ứng dụng xóa mọi kết nối, cài đặt, danh sách và báo cáo đã lưu trên điện thoại rồi đóng lại như vừa mới cài đặt.

Chưa rõ mình cần gì? [Proxy, VPN, Tor hay DNS](vpn-proxy-tor-dns.vi.md). Muốn bỏ hẳn VPN? [Tắt hoặc xóa VPN](turn-off-vpn.vi.md) và [hủy gói trả phí](cancel-vpn-subscription.vi.md).

Bạn không muốn dùng máy chủ của người lạ? Hãy lấy [proxy hoặc VPN từ người bạn tin tưởng](i-have-a-key.vi.md) hoặc tự lập [máy chủ riêng](own-server.vi.md). Những địa chỉ mà chính ứng dụng truy cập được ghi rõ tại [Quyền riêng tư](../privacy.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
