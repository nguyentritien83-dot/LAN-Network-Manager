# Kết quả Windows lần 1 (2026-12-16, 11:28)

Nguồn: `20261216_112803.zip`, sha256 `37eeb1b140fb8a8cc0e4c8f3440bc8f28d8f65de7d64bad3f0abcf67ada9420b`; giải nén không lỗi (kết quả không kèm danh sách hash riêng).
Máy: Windows 11 (10.0.26200), Python 3.14.10; máy có 3.14 và 3.15 (mặc định).

| Mục | Phân loại | Căn cứ |
|---|---|---|
| Khởi chạy ứng viên bằng `py -3.14` | PASS | `launch.txt` |
| E2E | PASS 20/20 | `e2e.json` |
| Thoát ứng dụng | PASS | mã 0, cổng đóng |
| selftest_current | 9/10; S6 INCONCLUSIVE (lỗi công cụ) | raw FAIL giữ nguyên |
| selftest_candidate | 9/11; S6, S7 INCONCLUSIVE (lỗi công cụ) | raw FAIL giữ nguyên |
| etc/hosts (phép đo) | INCONCLUSIVE - ENVIRONMENT INTERFERENCE, bằng chứng mạnh hơn | 100/100 bị 10054, ứng dụng nhận 0/100; đối chứng bình thường; khớp B7.2 |
| pytest | NOT TESTED | Python dùng để chạy không có pytest |

- Lỗi công cụ: `python.cmd` giả chỉ tìm `(3,<minor>)`, nên trả mã 1 cho lệnh `>= (3,9)`. `calls.log` cho thấy launcher đã qua bước kiểm tra phiên bản được phép và dừng ở lệnh thứ hai.
- `etc/hosts-ok2`: ứng dụng không nhận được yêu cầu, nên phản hồi rỗng trong phép đo không do ứng dụng. Chưa xác định phần mềm nào cắt. Không tính là PASS; test pytest tương ứng không được chạy lại lần này.
- Dòng "Du lieu:" của launcher in đường dẫn mặc định dù có `--data-dir` (tham số sau được dùng). Ghi nhận hiển thị, chưa sửa.
- Chuyển B7.7: CHƯA đủ điều kiện (cần hai selftest PASS). B7: PARTIAL.

## Thay đổi của kit v2 (rollback: chép `.bak_b7_kit2` đè lại, hoặc dùng kit cũ)
Sửa `python.cmd` giả trong `tools/b7_5_launcher_selftest.py`; thêm 1 test. Không đổi `run_lnm.bat`, bản ứng viên, `lnm/`, `lnm_ui/`. Bản sửa CHƯA chạy trên Windows.
