---
layout: guide
lang: vi
title: "Giúp người khác truy cập Internet"
description: "Chạy trình hỗ trợ Snowflake cho Tor từ Proxy Workbench với giới hạn hàng ngày và khung giờ."
entrance: expert
order: 33.5
---

# Giúp người khác truy cập Internet

[English](help-others-connect.md)

Mạng Internet của bạn thông thoáng và bạn muốn giúp người ở vùng mạng bị hạn chế truy cập Tor mà các trang web không thấy địa chỉ IP của bạn.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Cài `snowflake-proxy` từ Tor Project. Làm theo [hướng dẫn cài đặt Snowflake độc lập](https://community.torproject.org/relay/setup/snowflake/). Nếu không muốn cài chương trình riêng, bạn có thể dùng tiện ích trình duyệt của [Snowflake](https://snowflake.torproject.org/). Các bước còn lại dành cho chương trình độc lập.
2. Mở trang hỗ trợ trong Proxy Workbench. Đi tới **Internet → All ways and settings → For experienced people → Log and other tools → Help people you do not know** (Internet → Tất cả cách và cài đặt → Dành cho người có kinh nghiệm → Nhật ký và công cụ khác → Giúp người bạn không quen).
3. Chọn tệp chương trình. Nếu Proxy Workbench không tự tìm thấy `snowflake-proxy`, nhấn **Choose…** (Chọn…) rồi chọn tệp.
4. Chọn giới hạn. Nhập **People at the same time** (Số người cùng lúc) (từ 1 đến 100), giới hạn tùy chọn **Traffic per day, MB** (Lưu lượng mỗi ngày, MB), và khung giờ địa phương tùy chọn (**From what time** (Từ giờ nào) và **Until what time** (Đến giờ nào)). Bỏ chọn ô pin và mạng có tính phí để chương trình tự tạm dừng.
5. Đọc cảnh báo rồi bật lên. Nhấn **See what will change** (Xem điều gì sẽ thay đổi), đọc cảnh báo (người bạn giúp và Tor Project sẽ thấy địa chỉ IP của bạn; các trang web thấy máy chủ đầu ra Tor; tốc độ tải lên có thể chậm hơn), đánh dấu **I have read this and want to help** (Tôi đã đọc và muốn giúp) rồi nhấn **Start helping** (Bắt đầu giúp).
6. Dừng hoặc đổi giới hạn bất cứ lúc nào. Nhấn **Stop helping** (Ngừng giúp) để tạm dừng và sửa cài đặt. Để giúp trực tiếp một người bạn hoặc chuyển ứng dụng không cần mạng, xem [Chia sẻ mạng Internet với người thân](help-relatives.vi.md) và [Chuyển ứng dụng không cần Internet](without-internet.vi.md).

## Nếu không hoạt động

Hãy đảm bảo bạn chọn đúng tệp thực thi `snowflake-proxy`. Điền cả hai ô giờ hoặc để trống cả hai để giúp suốt ngày đêm. NAT nghiêm ngặt hoặc tường lửa có thể chặn chuyển tiếp; xem thêm tùy chọn trong [Cho người khác truy cập](../vpn/access-for-others.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
