---
layout: guide
lang: vi
title: "Tôi có thể dùng Proxy Workbench ở nơi làm việc không?"
description: "Giấy phép AGPL-3.0 và GPL-3.0 cho phép dùng thương mại và nội bộ. Giải thích dễ hiểu ý nghĩa giấy phép và những điều cần hỏi quản trị viên CNTT."
entrance: open
order: 4.8
---

# Tôi có thể dùng Proxy Workbench ở nơi làm việc không?

[English](use-at-work.md)

Có. Các giấy phép mã nguồn mở của Proxy Workbench cho phép dùng miễn phí trong công ty, kể cả cho công việc thương mại và nội bộ. Trước khi cài lên máy tính công ty hoặc chạy trên mạng công ty, hãy hỏi quản trị viên CNTT của bạn. Trang này không phải tư vấn pháp lý.

## Giải thích đơn giản về AGPL-3.0 và GPL-3.0

- **Chương trình máy tính, gói Python và container:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Ứng dụng Android:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (có tích hợp sẵn nhân Mihomo).
- **Sử dụng nội bộ và thương mại:** được phép miễn phí. Chạy nhiều bản sao bên trong cùng một tổ chức không được coi là phân phối ([Hỏi đáp GNU GPL](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Thay đổi giữ trong nội bộ công ty:** bạn không phải công bố mã nguồn nếu không ai bên ngoài tổ chức nhận bản đã sửa hoặc truy cập nó qua mạng.
- **Thay đổi chia sẻ ra ngoài hoặc qua mạng:** nếu bạn chuyển bản đã sửa cho người khác, hoặc theo AGPL-3.0 cho phép người dùng bên ngoài dùng bản đã sửa qua mạng, bạn phải cung cấp cho họ mã nguồn đã sửa theo cùng giấy phép ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Không có bảo hành.** Xem thêm: [Giấy phép](../program/licences.md).

## Máy tính công ty và dữ liệu công ty

1. **Hỏi quản trị viên CNTT trước.** Quy định công ty thường hạn chế cài đặt ứng dụng, thay đổi cài đặt proxy/DNS hoặc vượt tường lửa công ty.
2. **Không bao giờ gửi dữ liệu công việc qua máy chủ của người lạ.** Máy chủ và proxy công cộng miễn phí thuộc về người lạ, họ thấy tên trang web và lưu lượng không mã hóa ([Có an toàn không?](is-it-safe.vi.md)). Với công việc, chỉ dùng proxy được công ty duyệt hoặc [máy chủ của riêng bạn](own-server.vi.md).
3. **Dành cho kiểm tra bảo mật.** Mọi máy chủ đích và tệp cục bộ đều được ghi rõ trong [Tài liệu kỹ thuật về quyền riêng tư](../privacy-technical.md). Có thể tắt kiểm tra cập nhật tự động bằng `PROXY_WORKBENCH_UPDATES=off`.
4. **Đọc giấy phép ngay trong ứng dụng.** Trên máy tính, mở **How it works → Licenses** (Cách hoạt động → Giấy phép). Trên Android, mở **Thêm → Trợ giúp → Giấy phép**.

Hãy kiểm tra cả quy định tại địa phương: [VPN có hợp pháp ở nơi bạn sống không?](is-vpn-legal.vi.md).

Có gì không hoạt động? Hãy hỏi AI hoặc viết cho dự án trên [Telegram](https://t.me/david1799) hoặc [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
