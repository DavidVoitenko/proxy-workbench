---
layout: guide
lang: vi
title: "Văn phòng nhỏ, nhân viên nghỉ việc và hồ sơ khách hàng"
description: "Chia sẻ quyền truy cập cho tối đa mười người, thu hồi khi có người rời đi và tách riêng tài khoản khách hàng của agency."
entrance: expert
order: 34
---

# Văn phòng nhỏ, nhân viên nghỉ việc và hồ sơ khách hàng

[English](small-team.md)

Bạn quản lý một nhóm nhỏ hoặc agency và cần mời tối đa mười người, ngắt quyền truy cập khi có người rời đi và tách riêng tài khoản khách hàng.

Chương trình trên máy tính chưa có bằng tiếng Việt và hiển thị bằng tiếng Anh. Vì vậy, tên các nút của chương trình ở đây được viết bằng tiếng Anh, kèm nghĩa trong ngoặc.

1. Trước tiên hãy chuẩn bị máy chủ đáng tin cậy. Kiểm tra giấy phép và quy định nơi làm việc ([Tôi có thể dùng Proxy Workbench tại nơi làm việc không?](use-at-work.vi.md)). Hãy dùng [máy chủ của riêng bạn](own-server.vi.md) hoặc proxy trả phí do nhóm sở hữu, không bao giờ dùng máy chủ miễn phí của người lạ cho dữ liệu công việc.
2. Mời tối đa mười người với giới hạn và thời hạn. Trong **Internet → All ways and settings → For experienced people → Share my internet** (Internet → Tất cả cách và cài đặt → Dành cho người có kinh nghiệm → Chia sẻ mạng của tôi), hãy đặt số khách (tối đa 20), dung lượng mỗi ngày cho từng người và số ngày (1 đến 365), xem trước các cổng đang mở rồi gửi cho mỗi người một lời mời riêng ([Cấp quyền truy cập cho người khác](../vpn/access-for-others.md)). Các trang web mà khách mở sẽ thấy địa chỉ IP của bạn. Để cấp gói đăng ký riêng cho từng thiết bị (tối đa 32 quyền hoạt động, từ 60 giây đến 90 ngày), dùng [Quyền thiết bị](../vpn/vpn-grants.md). Để truy cập API v1 chỉ đọc tới nhóm hoặc bộ sưu tập, dùng [Quyền truy cập nhóm](../gateway/team-access.md).
3. Thu hồi quyền truy cập khi có người nghỉ việc. Trong **Share my internet** (Chia sẻ mạng của tôi), nhấn **Turn off** (Tắt) ở dòng của người đó để mọi người khác vẫn làm việc bình thường (khách dùng Hysteria 2 có thể cần kết nối lại). Với gói đăng ký thiết bị, mở **Sources → Manage device access** (Nguồn → Quản lý quyền truy cập thiết bị) rồi chọn **Revoke access** (Thu hồi quyền) (hoặc chạy `vpn-grants revoke`). Với khóa API, chạy `team-access revoke --key-id <ID>`.
4. Đổi các khóa tĩnh dùng chung. Việc thu hồi gói đăng ký sẽ ngừng các lượt tải mới, nhưng không xóa được khóa máy chủ tĩnh đã lưu trên thiết bị cũ. Hãy thay khóa đó trên máy chủ của bạn.
5. Tách riêng tài khoản khách hàng (khi được khách hàng đồng ý). Lưu proxy riêng của từng khách trong **My proxies** (Proxy của tôi), hoặc tạo một cổng TCP nội bộ riêng cho mỗi khách trong **Rotating Gateway → Group ports** (Cổng xoay vòng → Cổng nhóm) ([Cổng nhóm](../gateway/group-ports.md)).
6. Gắn mỗi cổng khách hàng với một hồ sơ trình duyệt riêng. Xuất các cổng cho tiện ích trình duyệt ([Nhóm trình duyệt](../gateway/browser-groups.md)) hoặc gửi chúng tới các hồ sơ riêng bằng nút **To an antidetect browser** (Gửi sang trình duyệt antidetect) ([Trình duyệt antidetect](../gateway/antidetect.md)).

## Nếu không hoạt động

Nếu nhà mạng chặn chia sẻ kết nối đến, hãy cân nhắc dùng [máy chủ của riêng bạn](own-server.vi.md). Các cổng nhóm sẽ tắt sau khi khởi động lại ứng dụng, vì vậy hãy bật lại khi cần. Nếu đồng nghiệp cũ vẫn kết nối được, hãy kiểm tra xem họ có sao chép khóa tĩnh riêng nào sang thiết bị của mình không.

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
