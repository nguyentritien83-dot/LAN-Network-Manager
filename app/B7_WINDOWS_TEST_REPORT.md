# B7.2 – Báo cáo kiểm thử Windows

## 1. Kết luận trạng thái
**Windows runtime: NOT TESTED.** Môi trường phát triển là Linux, không có Windows và không có ảo hoá (đã ghi nhận ở B5). Không dùng Wine/Docker Linux thay thế. Bộ kiểm thử Windows đã được chuẩn bị nhưng **chưa từng được chạy trên Windows**; không có mục nào dưới đây được đánh dấu PASS trên Windows.

## 2. Ma trận 15 mục kiểm tra tối thiểu
Cột "Windows" là trạng thái theo định nghĩa của chỉ thị (PASS chỉ khi chạy thật trên Windows). Cột "Bằng chứng tương đương (Linux)" chỉ là bằng chứng gián tiếp, **không thay thế** Windows.
| # | Mục | Windows | Bằng chứng tương đương (Linux, Python 3.9.25 thật) | Mục trong ps1 |
|---|---|---|---|---|
| 1 | Khởi động bằng `run_lnm.bat` | NOT TESTED | Kiểm tra tĩnh tệp .bat (CRLF, cờ, mã thoát); tiến trình `python -m lnm_ui` chạy thật | W04 |
| 2 | Mở giao diện qua localhost | NOT TESTED | test tiến trình thật PASS | W04 |
| 3 | Dashboard và điều hướng | NOT TESTED | E2E + 5 test Chromium (3.13) PASS | W05 |
| 4 | Discovery bằng fixture | NOT TESTED | E2E E07/E08 PASS | W05 |
| 5 | Link Speed | NOT TESTED | E2E E09 PASS | W05 |
| 6 | Topology | NOT TESTED | E2E E10 PASS | W05 |
| 7 | Integrated Snapshot | NOT TESTED | E2E E11 PASS | W05 |
| 8 | Multi-subnet fixture | NOT TESTED | E2E E13 PASS (sau sửa lỗi cùng giây) | W05 |
| 9 | Xuất CSV/JSON | NOT TESTED | E2E E14/E15 PASS | W05 |
| 10 | Unicode / đường dẫn tiếng Việt | NOT TESTED | Chạy cả quy trình trong thư mục `Dữ liệu LNM thử\dữ liệu` và giải nén gói vào `Phần mềm LNM thử` PASS | W02, W05 |
| 11 | Ghi tệp, backup, restore | NOT TESTED | 6 test sao lưu/phục hồi PASS (không ghi đè, SHA256, zip-slip) | W09, W10 |
| 12 | Đóng ứng dụng, giải phóng cổng | NOT TESTED | test: lệnh đóng → thoát mã 0, cổng không còn lắng nghe | W08 |
| 13 | Lỗi khi cổng bận | NOT TESTED | test: giữ cổng → thoát mã 4, không Traceback; hai bản cùng cổng → bản 2 mã 4, bản 1 vẫn phục vụ | W07 |
| 14 | Log không chứa secret | NOT TESTED | E20 + test_b6_security_review PASS | W05 |
| 15 | Chỉ truy cập từ localhost | NOT TESTED | bind 127.0.0.1 + Host lạ 403 PASS | W06 |
Ngoài ra W03 chạy toàn bộ pytest (kể cả 9 test Windows thật của B5 hiện **SKIPPED** trên Linux; SKIPPED không tính là PASS) và W11/W12 (không cần Administrator; thiếu Python) ở trạng thái NOT TESTED, làm thủ công.

## 3. Kết quả chạy thực tế trong môi trường hiện có (Linux)
| Môi trường | Passed | Failed | Skipped |
|---|---|---|---|
| Python 3.9.25 | 982 | 0 | 14 |
| Python 3.11 | 982 | 0 | 14 |
| Python 3.12 | 982 | 0 | 14 |
| Python 3.13 (+Chromium) | 987 | 0 | 9 |
- Skipped: test chỉ-Windows (9 của `test_windows_real.py`/ACL) và 5 test trình duyệt khi thiếu playwright; 1 test quyền thư mục bị bỏ qua khi chạy bằng root. Không chỉnh test cũ để làm đẹp số (ngoại lệ hẹp ở mục 4 của B7_IMPLEMENTATION_REPORT.md, có công khai).
- Gói giải nén vào `/tmp/sim/Phần mềm LNM thử/LNM_B7/` (đường dẫn tiếng Việt): `SHA256SUMS.txt` khớp 100%, chạy 982 passed / 14 skipped trên Python 3.9.25, không để lại `.pyc` khi chạy với `-p no:cacheprovider`. Đây là gói mô phỏng (trước khi thêm báo cáo cuối), không phải gói phát hành.

## 4. Lệnh để người dùng chạy trên Windows lab
Xem `B7_RUNBOOK.md` mục 8. Tóm tắt (PowerShell, không cần Administrator):
```
Set-ExecutionPolicy -Scope Process Bypass
.\tools\run_b7_windows_tests.ps1 -PackageZip .\LNM_B7_portable.zip -ExpectedSha256 <SHA256 trong B7_PACKAGE_HASH.txt> -PyLauncherVersion 3.9
```
Giải thích: đặt chính sách chạy script chỉ cho phiên hiện tại; script kiểm hash gói, giải nén vào thư mục tạm, tạo venv, cài pytest từ PyPI (hoặc `-OfflineWheelDir`), chạy test, khởi động ứng dụng ở `127.0.0.1:18765`, kết nối thử tới IP khác **của chính máy** (không quét), rồi đóng và dọn. Không đụng mạng bệnh viện, không ghi registry. Kết quả: `results_b7\b7_windows_results_py3.9.json`; trạng thái PASS/FAIL/NOT TESTED từng mục. Mã thoát 0/1/3. Script chưa được thực thi trên Windows; soát tĩnh: cân bằng ngoặc, UTF-8 BOM cho PowerShell 5.1, tên tham số khớp tài liệu.
Ghi chú: nếu `New-Item`/`Expand-Archive` bị chặn bởi chính sách máy, báo lại kết quả thay vì nới chính sách.

## 5. Rủi ro Windows còn mở (chưa kiểm chứng)
SO_EXCLUSIVEADDRUSE hoạt động như thiết kế (W07); mã hoá console (`chcp 65001`) và hiển thị tiếng Việt trong cửa sổ lệnh; `webbrowser.open`; chặn bởi phần mềm diệt virus/AppLocker với `.bat` tải về (Mark-of-the-Web: có thể phải "Unblock" gói zip trước khi giải nén); firewall Windows có thể hỏi khi bind cổng (chỉ 127.0.0.1 nên thường không hỏi).
