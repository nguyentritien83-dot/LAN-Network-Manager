# Thiết kế LAB cô lập (CHƯA TRIỂN KHAI, Operational: NOT AVAILABLE)

Bổ sung cho `B7_OPERATIONAL_READINESS.md`; không thay thế cổng phê duyệt ở mục 1 của tài liệu đó.

- **Cách ly:** một máy chạy LNM, một switch thử, 2-3 máy giả lập; không nối uplink, Wi-Fi hay mạng bệnh viện. Rút mọi giao tiếp mạng khác trước khi thử.
- **Địa chỉ:** dải riêng dành cho LAB, ghi trong văn bản phê duyệt. Danh sách được duyệt mặc định rỗng.
- **Credential:** chỉ tài khoản SNMPv3 authPriv read-only tạo riêng cho LAB, nhập mỗi phiên, không lưu. Không dùng tài khoản thật.
- **Thứ tự thử:** (1) thiết bị mô phỏng; (2) giới hạn tốc độ, timeout, dừng khẩn, audit; (3) thiết bị thử thật.
- **Đạt khi:** bắt gói ở cổng mirror cho thấy không có gói ngoài dải duyệt, không có SNMP SET, không vượt giới hạn; dừng khẩn có hiệu lực trong 1 giây.
- **Cần có trước khi viết mã:** phê duyệt bằng văn bản, danh sách thiết bị, người chịu trách nhiệm, khung giờ.
