# B7.7 - Báo cáo (2026-12-16)

**B7: PARTIAL** (chờ Technical Lead review; còn mục chưa kiểm tra).

## Bằng chứng chuyển B7.7
`20261216_132939.zip`, sha256 `e1b3b15b7ad29ab54002b05e3c86c3198b3d2a8cf320706cd5d9881e2e70b97c`, Windows 11 (10.0.26200), Python 3.14.10:
- selftest launcher cũ 10/10; ứng viên 11/11.
- Khởi chạy thật ứng viên bằng `py -3.14`: PASS; E2E 20/20; thoát mã 0.
- etc/hosts: 100/100 lỗi 10054, ứng dụng nhận 0/100, đối chứng 100/100 bình thường: INCONCLUSIVE - ENVIRONMENT INTERFERENCE, chưa rõ phần mềm nào. Không tính PASS.

## Thay đổi so với B7.6
- `run_lnm.bat`: các dòng lệnh giống hệt bản ứng viên đã kiểm; chỉ sửa dòng chú thích `rem`.
- Selftest chuyển kỳ vọng sang hành vi mới (S3, S7, S11); test B7.5 cập nhật tương ứng.
- Bộ phân loại, phép đo hosts, tài liệu. `lnm/`, `lnm_ui/` không đổi.

## Chưa kiểm tra
- Gói B7.7 (sau đóng gói) trên Windows: NOT TESTED; gồm selftest đã sửa kỳ vọng và bấm đúp `run_lnm.bat`.
- pytest trên Windows cho B7.6/B7.7: NOT TESTED.
- W03: INCONCLUSIVE; W11/W13: PASS WITH LIMITATION. Operational: NOT AVAILABLE.

## Rollback
Dùng nguyên gói `LNM_B7_6_portable.zip` (không bị thay đổi). Riêng launcher: chép `run_lnm.bat.bak_b7_6` đè `run_lnm.bat`.
