# B7 – Báo cáo triển khai

**Trạng thái:** B7.1, B7.3, B7.4, B7.5 hoàn thành trong phạm vi môi trường Linux. **B7.2 (Windows thật): NOT TESTED** — đã chuẩn bị bộ kiểm thử và lệnh chạy. Chờ Technical Lead đánh giá; không tự tuyên bố nghiệm thu.

## 1. Baseline và bảo toàn
- Gói chuẩn `dist/LNM_B6_portable.zip` SHA256 thực tế `6c94ef0511445f74e62bcba0923ed7b1adaeb448dcd07afb797429431ef3114d` = giá trị dự kiến (đã kiểm). Gói **không bị thay thế/ghi đè**; gói mới là tệp riêng `dist/LNM_B7_portable.zip` (hash trong `B7_PACKAGE_HASH.txt`). Lý do phát hành gói mới: có sửa lỗi ở mục 3.
- Baseline B7: `B7_BASELINE_HASH.txt` (tạo trước khi sửa). Sao lưu: `*.bak_b7_start`, `tests/*.bak_b7`.
- Không đổi: `lnm/**` (gồm 6 file nguồn B5), `ipc_v2` (kiểm hash 0 lệch). Đã đổi `lnm_ui/server.py`, `lnm_ui/__main__.py`, `lnm_ui/app_core.py` — **chỉ** theo lỗi có test tái hiện (mục 3). Hash trước/sau: baseline vs `B7_FINAL_HASH.txt`.

## 2. B7.1 – Rà soát gói Windows (kết quả)
| Hạng mục | Kết quả |
|---|---|
| `run_lnm.bat` | Đã rà. Thêm `LNM_NO_BROWSER`, `LNM_NONINTERACTIVE` (không `pause` khi tự động), chú giải mã thoát 2/3/4. CRLF giữ nguyên, thuần ASCII. Windows: NOT TESTED |
| Python 3.9+ | Bat kiểm `sys.version_info >= (3,9)`; thông báo + mã 3 nếu thiếu |
| Cấu trúc portable, fixture | Gói giải nén kiểm đủ (bat, lnm, lnm_ui+static, fixtures, tools, tests, tài liệu, SHA256SUMS) |
| Khởi động / đóng | Chạy tiến trình thật; lệnh đóng → thoát 0, cổng giải phóng (test) |
| Cổng bận | **Lỗi tìm thấy & sửa** (mục 3.1). Mã 4 |
| Thiếu Python/module | Thông báo rõ; gói chỉ dùng thư viện chuẩn |
| Quyền ghi dữ liệu | Thư mục không ghi được → mã 3, không Traceback (test) |
| Log và lỗi | Không lộ bí mật; log HTTP không ghi chuỗi truy vấn (B6) |
| Sao lưu/phục hồi | **Công cụ mới** `tools/lnm_data_backup.py` + test (mục 4) |
| 127.0.0.1, không quét, không kết nối, không ghi đè | Giữ nguyên, có test |

## 3. B7.3 – Lỗi có kiểm soát (mỗi lỗi: test tái hiện trước, nguyên nhân, thay đổi nhỏ nhất, hoàn tác)
| # | Lỗi | Nguyên nhân | Sửa | Test (FAIL trên mã cũ → PASS) |
|---|---|---|---|---|
| 3.1 | Cổng bận: in Traceback, không dọn | `serve()` ném OSError ở bind, không bắt | `__main__`: bắt OSError, thông báo gọn, `ctl.close()`, mã 4 | `test_cong_ban_bao_loi_gon_ma_thoat_4`, `test_chay_hai_ban_cung_cong...` |
| 3.2 | Chạy 1 subnet rồi nhiều subnet trong cùng giây → "Integrated Snapshot hỏng: không khớp ảnh chụp con" | `snapshot_id` của B4 có độ phân giải 1 giây → hai ảnh chụp cùng id; `_load_sub` lấy ảnh cũ | Lớp UI: `_run_job` chờ sang giây mới khi dùng đồng hồ thật (tối đa 2 giây). **Không sửa B4**; điểm yếu nằm ở B4 (id trùng cùng giây) — ghi nhận cho Technical Lead | `test_chay_lien_tiep_trong_cung_giay...` |
| 3.3 | `commonpath` khác ổ đĩa → HTTP 500 | `ValueError` không bắt | `report_path`: bắt → 400 `BAD_PATH` | `test_commonpath_loi_valueerror_tra_400...` (+ `test_ntpath_khac_o_dia...` xác nhận cơ chế bằng `ntpath`) |
| 3.4 | Windows: nhiều tiến trình cùng bind một cổng | `allow_reuse_address=True` → SO_REUSEADDR (ngữ nghĩa khác trên Windows) | `server_bind`: Windows dùng SO_EXCLUSIVEADDRUSE, không dùng SO_REUSEADDR | `test_windows_khong_dung_SO_REUSEADDR...` (ổ cắm giả). **Bằng chứng mức tĩnh/mô phỏng; xác nhận thật ở W07 trên Windows** |
Hoàn tác từng lỗi: chép `*.bak_b7_start` của tệp tương ứng đè lại. Hồi quy toàn bộ sau sửa: xem B7_WINDOWS_TEST_REPORT.md mục 3.

**Hai rủi ro đã ghi nhận ở B6**
- *`commonpath` khác ổ đĩa:* đã chứng minh cơ chế (`ntpath.commonpath` ném ValueError; `ntpath.join(base,"D:","x")` đổi ổ) và tái hiện đường dẫn lỗi → trước: 500 (đã lọc, không lộ dữ liệu); nay 400. Mức: thấp, đã sửa.
- *`abspath` không phân giải symlink:* test ghi nhận hành vi (tệp đích của symlink đặt trong thư mục báo cáo sẽ tải được). Không có chức năng nào trong ứng dụng tạo tệp/symlink hoặc ghi tệp tuỳ ý (test route). Kẻ tấn công cần quyền ghi vào thư mục dữ liệu, tức đã đọc được tệp đó trực tiếp → **không tạo leo thang đặc quyền; không sửa**. Nếu sau này thư mục báo cáo được chia sẻ/đồng bộ cho người khác, nên dùng `realpath` (đề xuất, chưa làm vì chưa có bằng chứng nguy cơ).

## 4. Điều chỉnh test đã chấp nhận (công khai)
Thêm `import socket` + hai dòng đặt SO_EXCLUSIVEADDRUSE vào `server.py` làm hai test bảo vệ B6 (cấm `socket` trong `lnm_ui`) thất bại. Em **không bỏ** các test đó mà thêm ngoại lệ hẹp: chỉ ba dòng đúng nguyên văn được bỏ qua (`_strip_b7_socket_exception`); mọi cách dùng socket khác (`socket.socket`, `connect`…) vẫn bị chặn. Sao lưu: `tests/test_ui.py.bak_b7`, `tests/test_b6_security_review.py.bak_b7`. Đề nghị Technical Lead xem xét ngoại lệ này.

## 5. Tệp mới/sửa
Mới: `tools/lnm_data_backup.py`, `tools/b7_e2e_smoke.py`, `tools/run_b7_windows_tests.ps1`, `tests/test_b7_pilot.py` (16 test), `B7_RUNBOOK.md`, `B7_OPERATIONAL_READINESS.md`, `B7_WINDOWS_TEST_REPORT.md`, báo cáo này, `B7_BASELINE_HASH.txt`, `B7_FINAL_HASH.txt`, `B7_PACKAGE_HASH.txt`. Sửa: `lnm_ui/server.py`, `lnm_ui/__main__.py`, `lnm_ui/app_core.py`, `run_lnm.bat`, `tools/build_portable_zip.py` (gói B7, `--root-name`), `tests/test_ui.py`, `tests/test_b6_security_review.py` (ngoại lệ mục 4), `CHANGELOG.md`, `DEPLOY_WINDOWS.md`.

## 6. B7.4 – Operational mode
Chỉ thiết kế: `B7_OPERATIONAL_READINESS.md` (cổng phê duyệt, subnet được duyệt, ICMP/ARP giới hạn, SNMPv3 authPriv read-only, credential mã hoá, timeout/retry/rate limit/circuit breaker, audit log chuỗi băm, dừng khẩn cấp, tách dữ liệu thật/fixture, bảo vệ dữ liệu, không đổi cấu hình thiết bị) kèm 6 quyết định còn mở. Các giá trị số là đề xuất cần phê duyệt. **Không có mã adapter thật; Operational mode vẫn NOT AVAILABLE.**

## 7. Giới hạn
Windows NOT TESTED (kể cả `run_lnm.bat`, `.ps1`, SO_EXCLUSIVEADDRUSE, UI trên Windows). Không có installer. Chưa kiểm chứng với dữ liệu thật hoặc mạng thật. Không bật/triển khai trên máy bệnh viện. Điểm yếu B4 (id snapshot cùng giây) mới được khắc phục ở lớp UI.
