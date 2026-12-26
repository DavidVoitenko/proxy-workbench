---
layout: guide
lang: vi
title: "Dùng lại Telegram"
description: "Bật tin nhắn Telegram không cần máy chủ và không cần tài khoản khi ứng dụng đang chạy."
entrance: open
order: 7
---

# Dùng lại Telegram

[English](telegram.md)

Trên máy tính, bạn không cần máy chủ nào cả. Ứng dụng sẽ mở một web proxy nội bộ trên `127.0.0.1` (MTProto/SOCKS5) và chuyển lưu lượng Telegram bên trong TLS WebSocket tới cổng web chính thức (`web.telegram.org`, [giao thức truyền tải Telegram MTProto](https://core.telegram.org/mtproto/mtproto-transports)), không qua máy chủ của người khác. Khi bật chế độ vượt chặn không cần máy chủ, ứng dụng đi qua đó; còn nếu địa chỉ web gặp lỗi khi VPN đang kết nối, proxy sẽ chuyển sang VPN đang chạy. Nhà mạng của bạn có thể thấy địa chỉ đó. Telegram vẫn tự mã hóa tin nhắn như bình thường. Cách này dùng cho nhắn tin. Để gọi điện, hãy [kết nối bằng một nút](connect.vi.md) và bật [**Entire computer** (Toàn bộ máy tính)](whole-computer.vi.md). Nếu bạn cần proxy SOCKS5 đã kiểm tra, xem [proxy miễn phí đang hoạt động cho Telegram](free-telegram-proxy.vi.md).

**Nút cần dùng: Turn on for Telegram (Bật cho Telegram)**

## Trên máy tính

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Mở Proxy Workbench rồi chọn **Internet** ở bên trái. Chưa có ứng dụng? [Tải xuống](https://proxyworkbench.com/download.vi.html) rồi [mở an toàn](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Nhấn **All ways and settings** (Tất cả cách và cài đặt), sau đó nhấn **Free ways: without a server, Telegram** (Cách miễn phí: không cần máy chủ, Telegram) và chọn **Telegram**.
3. Nhấn **Turn on for Telegram** (Bật cho Telegram). Khi nút đổi thành **Open in Telegram** (Mở trong Telegram), hãy nhấn nút đó lần nữa.
4. Telegram sẽ hiện một cửa sổ nhỏ về máy chủ proxy có địa chỉ `127.0.0.1`. Đó chính là máy tính của bạn. Nhấn **Connect Proxy**.
5. Sau vài giây, các cuộc trò chuyện sẽ bắt đầu cập nhật.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram đã được bật, có nút Open in Telegram" width="440">

**Điều cần biết.** Proxy Workbench không bao giờ hỏi mã xác nhận hay mật khẩu tài khoản Telegram của bạn.

Hãy để ứng dụng tiếp tục chạy trong khi dùng Telegram. Bạn có thể đóng trang web của ứng dụng trên trình duyệt: nó vẫn chạy cho đến khi bạn thoát hẳn (trên Mac ở thanh menu cạnh đồng hồ, trên Windows bằng mục **Quit Proxy Workbench** trong menu Start). Sau mỗi lần khởi động lại ứng dụng, hãy bật lại mục này một lần nữa. Cách này chỉ áp dụng cho Telegram trên máy tính này.

## Trên điện thoại Android

1. Mở [Workbench VPN](phone-android.vi.md) rồi chạm **Kết nối**.
2. Đợi hiện **Đã kết nối** rồi nhìn dòng bên dưới. Có ghi tên quốc gia không? Nếu có, Telegram đang đi qua máy chủ. Hãy mở ứng dụng.
3. Dòng đó ghi **Không dùng máy chủ**? Các trang web khác có thể mở được, nhưng Telegram có thể vẫn bị chặn. Chạm **Quốc gia**, chọn một quốc gia rồi kết nối lại: lúc này ứng dụng chỉ dùng máy chủ.

Trên iPhone, hãy chọn một trong [ba cách này](phone-iphone.vi.md).

## Khi không còn cần nữa

Trong Telegram, mở **Settings → Advanced → Connection type** rồi chọn **Disable proxy**. Nếu bạn gỡ Proxy Workbench mà quên bước này, Telegram sẽ tiếp tục tìm proxy và không kết nối được.

## Nếu không hoạt động

- **Telegram cứ đang kết nối mãi.** Trong ứng dụng, nhấn **Turn off** (Tắt), sau đó nhấn lại **Turn on for Telegram** (Bật cho Telegram) và **Open in Telegram** (Mở trong Telegram).
- **Telegram ngừng chạy sau khi đóng ứng dụng hoặc khởi động lại máy tính.** Mở ứng dụng, vào lại chỗ cũ rồi nhấn **Turn on for Telegram** (Bật cho Telegram) lần nữa. Telegram sẽ tự kết nối lại. Hoặc tắt proxy theo hướng dẫn ở trên.
- **Không cách nào được.** Mạng của bạn có thể chặn cả trang web Telegram. Khi đó hãy [kết nối bằng một nút](connect.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
