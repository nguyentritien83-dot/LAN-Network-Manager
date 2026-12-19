# B7 – Sổ tay chạy thử LNM (Demo/Fixture) trên Windows

**Trạng thái:** hướng dẫn đã được soát tĩnh và kiểm chứng phần tương đương trên Linux. **Chưa từng chạy trên Windows (NOT TESTED).** Gói là bản **portable**, không phải trình cài đặt. Chế độ duy nhất: Demo/Fixture. Không quét mạng, không SNMP, không Agent, không HIS/CSDL.

## 1. Yêu cầu
- Máy thử/lab Windows 10/11 64-bit hoặc Windows Server 2016+ (không dùng máy chủ HIS hay máy đang vận hành).
- Python 3.9 trở lên (64-bit) cài từ python.org; tích chọn "py launcher". Không cần quyền Administrator.
- Trình duyệt hiện đại (Edge/Chrome). Không cần Internet để chạy ứng dụng.

## 2. Cài đặt (giải nén)
1. Kiểm tra gói: PowerShell: `Get-FileHash .\LNM_B7_portable.zip -Algorithm SHA256` và so với `B7_PACKAGE_HASH.txt`. **Sai hash → dừng, không chạy.**
   (Giải thích: lệnh chỉ đọc tệp và in mã băm; không thay đổi gì.)
2. Giải nén vào thư mục riêng, ví dụ `D:\LNM_thu\` (Explorer: chuột phải → Extract All). Đường dẫn có dấu tiếng Việt/khoảng trắng được hỗ trợ (đã kiểm trên Linux, Windows NOT TESTED).

## 3. Chạy
- Nhấp đúp `run_lnm.bat` → mở `http://127.0.0.1:8765/`. Dữ liệu ở `%LOCALAPPDATA%\LNM\data` (đổi bằng biến `LNM_DATA_DIR` hoặc `--data-dir`).
- Đổi cổng: `run_lnm.bat --port 8800`. Không mở trình duyệt: đặt `LNM_NO_BROWSER=1`.
- Trên giao diện: chọn fixture (1 hoặc nhiều subnet) → "Chạy quy trình" → Discovery, Link Speed, Topology, Cảnh báo → Báo cáo (xuất CSV/JSON) → Lịch sử.

## 4. Đóng
Nút "Thoát ứng dụng" (Cài đặt), hoặc `Ctrl+C` trong cửa sổ lệnh. Không đóng được khi đang có tác vụ chạy (chờ xong). Sau khi đóng, cổng được giải phóng.

## 5. Mã thoát của `run_lnm.bat` và xử lý sự cố
| Mã | Ý nghĩa | Cách xử lý |
|---|---|---|
| 0 | Đóng bình thường | – |
| 2 | Tham số sai (cổng ngoài 0–65535) | Dùng `--port` hợp lệ |
| 3 | Thiếu Python 3.9+ hoặc không tạo được thư mục dữ liệu | Cài Python; kiểm quyền ghi thư mục dữ liệu (đổi `LNM_DATA_DIR` sang thư mục bạn có quyền ghi) |
| 4 | Cổng bận | Đóng bản LNM đang chạy, hoặc dùng `--port` khác. Tìm tiến trình giữ cổng: `netstat -ano | findstr :8765` (chỉ liệt kê kết nối, không thay đổi) |
Thiếu module: gói chỉ dùng thư viện chuẩn; nếu báo `ModuleNotFoundError`, gói giải nén thiếu/hỏng → kiểm lại hash và giải nén lại.
Nhật ký: `<thư mục dữ liệu>\logs\`. Nhật ký đã lọc mật khẩu/token; vẫn không gửi ra ngoài khi chưa xem lại.

## 6. Sao lưu và phục hồi dữ liệu chạy thử
Đóng ứng dụng trước. Công cụ không ghi đè dữ liệu có sẵn.
```
python tools\lnm_data_backup.py backup  --data-dir "%LOCALAPPDATA%\LNM\data" --out-dir D:\LNM_sao_luu
python tools\lnm_data_backup.py verify  --zip D:\LNM_sao_luu\lnm_backup-<thời gian>.zip
python tools\lnm_data_backup.py restore --zip D:\LNM_sao_luu\lnm_backup-<thời gian>.zip --data-dir D:\LNM_phuc_hoi
```
`restore` chỉ vào thư mục chưa có hoặc rỗng (mã 2 nếu không); sai SHA256 hoặc gói hỏng → mã 3. Sau đó chạy `run_lnm.bat --data-dir D:\LNM_phuc_hoi`. Báo cáo đã xuất nằm trong `reports\export-<thời gian>\`, mỗi lần một thư mục mới.

## 7. Gỡ bỏ
Đóng ứng dụng → xóa thư mục giải nén → (nếu muốn) sao lưu rồi xóa `%LOCALAPPDATA%\LNM`. Gói không ghi registry, không tạo dịch vụ, không đổi PATH, không cài driver.

## 8. Chạy bộ kiểm thử Windows (người dùng thực hiện trên máy lab)
```
Set-ExecutionPolicy -Scope Process Bypass
.\tools\run_b7_windows_tests.ps1 -PackageZip .\LNM_B7_portable.zip -ExpectedSha256 <SHA256 trong B7_PACKAGE_HASH.txt> -PyLauncherVersion 3.9
```
Script: kiểm hash, giải nén vào đường dẫn tiếng Việt, tạo venv + pytest (cần PyPI; offline: `-OfflineWheelDir`), chạy toàn bộ test, khởi động bằng `run_lnm.bat`, chạy E2E qua 127.0.0.1, thử cổng bận, thử "chỉ localhost" (chỉ kết nối tới IP của chính máy), đóng ứng dụng + giải phóng cổng, sao lưu/phục hồi. Kết quả: thư mục `results_b7\` (JSON PASS/FAIL/NOT TESTED). Mã thoát 0/1/3. **Gửi lại thư mục `results_b7` để ghi nhận bằng chứng.** Hai mục không tự động (quyền Administrator; thiếu Python) làm thủ công và ghi lại.

## B7.1 - Ghi chu cong cu kiem thu
- Chay lai pilot bang goi B7.1 (LNM_B7_1_portable.zip) va START_B7_1_WINDOWS_PILOT.cmd; xem B7_1_HANDOVER.md.
- Kiem tra cong: python tools\b7_port_check.py --port 18765 (FREE / IN_USE / ERROR).
- Chi kiem tra tat ung dung: python tools\b7_e2e_smoke.py --url http://127.0.0.1:<cong> --shutdown-only
- Phan loai pytest: python tools\b7_classify_pytest.py <tep_pytest.txt>
