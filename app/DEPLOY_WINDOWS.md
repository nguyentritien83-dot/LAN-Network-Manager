# LNM – Đánh giá và hướng dẫn triển khai trên Windows (B5, chuẩn bị nền tảng)

Trạng thái: TÀI LIỆU CHUẨN BỊ. Chưa có ứng dụng hoàn chỉnh, chưa có bộ cài, chưa triển khai lên máy chủ bệnh viện.
Mọi nội dung "đã kiểm chứng" chỉ áp dụng cho môi trường Linux của máy kiểm thử; phần Windows ghi rõ NOT TESTED.

## 1. Cấu trúc thư mục đề xuất (máy trung tâm)
Chọn đường dẫn NGẮN (tổng dưới ~150 ký tự; tên tệp dài nhất do LNM sinh ra khoảng 90 ký tự, giới hạn MAX_PATH 260).
```
C:\LNM\
  app\        mã chương trình (chỉ đọc đối với tài khoản chạy dịch vụ)
  config\     config.json (tài khoản chạy dịch vụ chỉ được đọc)
  data\       kho JSON + bản sao lưu tự động (*.bak)
  logs\       lnm.log (xoay vòng)
  reports\    tệp xuất JSON/CSV
  backup\     bản sao lưu có chủ đích (copy cả data\)
```
Đường dẫn trong `config.json` là tương đối theo thư mục chứa tệp cấu hình hoặc tuyệt đối. Tên có dấu/khoảng trắng đã được kiểm thử (Linux), nhưng nên dùng đường dẫn ASCII.

## 2. Quyền truy cập (đề xuất, cần quản trị viên duyệt)
- Dùng một tài khoản dịch vụ riêng, KHÔNG phải quản trị viên miền; quyền Modify chỉ trên `data\`, `logs\`, `reports\`; Read trên `app\`, `config\`.
- Không đặt mật khẩu/community vào `config.json` hay log (LNM từ chối lưu khóa nhạy cảm và lọc log). Credential thật chưa được tích hợp ở giai đoạn này.
- Mọi thay đổi ACL do quản trị viên tự thực hiện; tài liệu này không yêu cầu thao tác đó.

## 3. Khởi động và dừng
Hiện chỉ có thư viện + dịch vụ tích hợp, chưa có tiến trình nền. Khi có, khuyến nghị tác vụ theo lịch (Task Scheduler) hoặc dịch vụ Windows, một thực thể duy nhất; dừng bằng cách chờ lần ghi hiện tại xong. Nếu tiến trình bị dừng giữa chừng: tệp gốc nguyên vẹn (đã kiểm thử bằng cách kết thúc tiến trình thật), có thể còn tệp `.tmp` mồ côi trong `data\` và có thể xoá tay khi ứng dụng đã dừng.

## 4. Sao lưu và phục hồi
- LNM tự giữ `backup_keep` bản `*.bak` cạnh từng kho. Phục hồi: `JsonStore.restore_latest_backup(tên_kho)` (bỏ qua bản hỏng).
- Sao lưu định kỳ: sao chép toàn bộ `data\` khi ứng dụng không ghi (hoặc dùng bản `*.bak`); thử phục hồi định kỳ trên máy khác.

## 5. Lưu ý đã phát hiện cho Windows
| Vấn đề | Xử lý trong B5 |
|---|---|
| Notepad lưu UTF-8 có BOM → tệp cấu hình/kho bị coi là hỏng | Đọc bằng `utf-8-sig` (tương thích ngược) |
| Tên thiết bị `CON`, `NUL`, `COM1`… | JsonStore từ chối |
| Windows không phân biệt hoa/thường | Tên kho luôn chuyển chữ thường |
| Đồng hồ thô (~15 ms) làm trùng tên bản sao lưu | Thêm số thứ tự, không ghi đè |
| Tệp đích bị khóa tạm (antivirus, trình xem) | Thử lại tối đa 5 lần chỉ với PermissionError, sau đó báo lỗi, tệp gốc nguyên vẹn |
| Console cp1252/cp437 không có chữ Việt làm log console sập | Handler console thay ký tự lỗi bằng `?` |

## 6. Rủi ro/quyết định còn mở (cần quản trị viên quyết định)
1. **CSV mở bằng Excel**: tệp CSV xuất ra là UTF-8 không BOM; Excel trên Windows có thể hiển thị sai chữ Việt. Giải pháp (thêm BOM cho CSV) làm đổi định dạng xuất đã nghiệm thu nên CHƯA làm.
2. Xoay vòng log khi có nhiều tiến trình cùng ghi một `lnm.log` có thể lỗi trên Windows: chỉ chạy MỘT tiến trình ghi log.
3. Đường dẫn dài >260 ký tự phụ thuộc cấu hình Windows; giữ thư mục ngắn.
4. Chưa kiểm chứng: Windows 10/11/Server 2016+, Python 3.9 trên Windows, tạm khóa tệp thật, ACL thật.

## 7. Đóng gói sau này (định hướng, chưa làm)
Thư viện thuần stdlib nên có thể đóng gói bằng Python embeddable hoặc trình đóng gói một tệp; cần thử trên máy Windows sạch. Chưa chọn công cụ.

## 8. Gói kiểm thử Windows (chạy trong MÁY ẢO hoặc máy thử Windows 10/11 x64, không dùng máy bệnh viện)
**Trạng thái trung thực:** `tests/test_windows_real.py` và `tools/run_windows_vm_tests.ps1` mới được rà soát tĩnh, CHƯA từng được thực thi trên Windows.
Mọi mục Windows hiện là NOT TESTED; B5 giữ PARTIAL.

Chuẩn bị: sao chép thư mục dự án vào VM (không chia sẻ thư mục có dữ liệu nhạy cảm); tạo checkpoint/snapshot VM trước; cài Python 3.9 x64 (và tùy chọn 3.11) từ python.org; nên ngắt mạng VM sau khi cài (hoặc dùng `-OfflineWheelDir`).

Chạy (PowerShell, trong thư mục dự án):
```
Set-ExecutionPolicy -Scope Process Bypass
.\tools\run_windows_vm_tests.ps1 -PyLauncherVersion 3.9 -WithAcl
.\tools\run_windows_vm_tests.ps1 -PyLauncherVersion 3.11        (tùy chọn, đối chiếu)
```
| Tham số | Ý nghĩa |
|---|---|
| `-PyLauncherVersion` | Phiên bản Python qua `py -X.Y` (mặc định 3.9). Kết quả đặt hậu tố `pyX.Y`. |
| `-WithAcl` | Bật test ACL thật (`icacls` deny/remove trên thư mục tạm của pytest). Script TỪ CHỐI (mã thoát 2) nếu Windows không nhận ra là máy ảo; biến `LNM_VM_ACL_TESTS` chỉ được đặt trong lúc chạy pytest rồi xoá. |
| `-ResultsDir` | Thư mục kết quả (mặc định `results\` trong dự án). |
| `-OfflineWheelDir` | Cài pytest từ thư mục wheel có sẵn, không dùng mạng. |

Mã thoát: 0 = tất cả đạt; 1 = có test/probe thất bại; 2 = từ chối chạy ACL ngoài máy ảo; 3 = lỗi môi trường (thiếu Python/venv/pytest).

Kết quả thu thập trong `results\`: `env_*`, `os_*`, `machine_*` (phiên bản Python/kiến trúc, Windows build, loại máy), `hash_*.csv` (SHA-256 mã nguồn trước khi chạy), `pip_*`, `probe_*.json` (platform_probe), `pytest_*.txt` (đầy đủ, có lý do test bị bỏ qua), `summary_*.json`. Không chứa mật khẩu/credential; có thể chứa tên máy/tên người dùng trong đường dẫn – xem lại trước khi gửi.
Test không có ở danh sách PASS nếu bị SKIPPED: một test Windows bị bỏ qua nghĩa là KHÔNG được kiểm chứng.
Script không quét mạng, không kết nối thiết bị, chỉ ghi vào `results\`, `.venv_pyX.Y`, thư mục tạm của pytest.
Dọn sau khi xong: xoá `.venv_py*`, `results\` (sau khi đã gửi), hoặc khôi phục checkpoint VM.

## 9. Chạy giao diện LNM (B6, Demo/Fixture)
**Trạng thái trung thực:** giao diện đã được kiểm thử trên Linux (Python 3.9–3.13) và Chromium; **chưa chạy trên Windows** (`run_lnm.bat` mới ra soát tĩnh). Windows: NOT TESTED.

| Việc | Cách làm |
|---|---|
| Khởi chạy | Giải nén gói vào thư mục ngắn (ví dụ `C:\LNM\app`), bấm đôi `run_lnm.bat`. Trình duyệt mở `http://127.0.0.1:8765/`. Không cần quyền Administrator. |
| Dữ liệu / nhật ký / báo cáo | Mặc định `%LOCALAPPDATA%\LNM\data` (đổi bằng biến `LNM_DATA_DIR` hoặc `run_lnm.bat --data-dir D:\LNM\data`). Gồm `store\` (kho JSON + `*.bak`), `logs\lnm.log` (xoay vòng, lọc bí mật), `reports\export-<thời gian>\` (mỗi lần xuất một thư mục mới). |
| Đóng ứng dụng | “Cài đặt” → “Thoát ứng dụng” (từ chối nếu đang có tác vụ chạy), hoặc Ctrl+C trong cửa sổ lệnh. Nếu bị tắt đột ngột khi đang chạy, lần mở sau sẽ đánh dấu lần chạy đó là INTERRUPTED (không đáng tin cậy). |
| Cổng/mạng | Chỉ lắng nghe `127.0.0.1` (không truy cập từ máy khác). Đổi cổng: `--port`. Không mở cổng tường lửa. |
| Chế độ | Chỉ Demo/Fixture. Operational: NOT AVAILABLE (chưa nghiệm thu). |
| Đóng gói | `python tools\build_portable_zip.py` tạo `dist\LNM_B6_portable.zip` (kèm `SHA256SUMS.txt`). **Đây không phải bộ cài đặt (installer)**; máy đích cần Python 3.9+. Installer (MSI/EXE) chưa được tạo. |
| Kiểm thử trên Windows | Mục 8 (`tools\run_windows_vm_tests.ps1`) – nay bao gồm cả bộ test giao diện (test trình duyệt tự bỏ qua nếu không có Playwright). |

## 10. B7 – Chạy thử trên Windows: gói portable, sao lưu/phục hồi, bộ kiểm thử
- Sổ tay đầy đủ: `B7_RUNBOOK.md` (cài/giải nén, chạy, đóng, mã thoát 0/2/3/4, cổng bận, thiếu Python, sao lưu/phục hồi, gỡ bỏ).
- Bộ kiểm thử Windows tự động: `tools/run_b7_windows_tests.ps1` (**chưa từng chạy trên Windows**; xem B7_WINDOWS_TEST_REPORT.md).
- Biến môi trường mới của `run_lnm.bat`: `LNM_NO_BROWSER=1` (không mở trình duyệt), `LNM_NONINTERACTIVE=1` (không `pause`).
- Cổng bận: `run_lnm.bat` thoát mã 4 với thông báo gọn (trước B7: in Traceback).
- Windows: máy chủ cục bộ dùng SO_EXCLUSIVEADDRUSE (không dùng SO_REUSEADDR) để hai tiến trình không cùng bind một cổng. Mới có bằng chứng tĩnh/mô phỏng; cần xác nhận bằng mục W07 trên Windows thật.
- Trạng thái Windows runtime: **NOT TESTED**. Operational mode: **NOT AVAILABLE** (thiết kế ở `B7_OPERATIONAL_READINESS.md`).

## 11. B7.5 - Python nao duoc `run_lnm.bat` tu chon
- Thu tu: `py -3.13` (uu tien) > `py -3.12` > `py -3.11` > `py -3.9` > `py -3.14`. Neu khong co `py`: dung `python` tren PATH, **chi khi** la 3.9/3.11/3.12/3.13/3.14.
- **Khong** dung `py -3`. Python **3.15 chua duoc kiem chung** va khong duoc tu chon (may chi co 3.15 se thay thong bao "Khong tim thay Python phu hop", ma thoat 3).
- Script khong tu cai Python, khong tai goi, khong doi PATH he thong. Tat tu-cai-dat cua Python Install Manager (`PYTHON_MANAGER_AUTOMATIC_INSTALL=0`) chi trong tien trinh cua script.
- Trang thai (B7.7): logic chon Python da chay tren Windows 11 voi Python 3.14.10 (xem `B7_WINDOWS_RESULT_20261216.md`, `B7_7_REPORT.md`); dung `py -3.14 tools\b7_5_launcher_selftest.py` de tu kiem tra (dung Python gia, khong cai gi).

