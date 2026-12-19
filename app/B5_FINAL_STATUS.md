# B5 – Windows Compatibility & Platform Hardening: TỔNG KẾT CHỐT GIAI ĐOẠN

**Kết luận: B5 = PARTIAL.** Chưa có bằng chứng thực thi trên Windows thật; không tự nâng lên PASS.

## 1. Bảng trạng thái
| Hạng mục | Trạng thái |
|---|---|
| Rà soát tĩnh gói kiểm thử Windows | PASS |
| Python 3.9 và 3.13 trên Linux (cũng chạy 3.11, 3.12) | PASS |
| Hồi quy 890 test (+9 test chỉ dành cho Windows bị bỏ qua, KHÔNG tính là đạt) | PASS |
| Mutation test phần sửa B5 (16/16 bị phát hiện) | PASS |
| Windows 10 thực tế | NOT TESTED |
| Windows 11 thực tế | NOT TESTED |
| Windows Server thực tế | NOT TESTED |
| Python 3.9 trên Windows | NOT TESTED |
| Khóa tệp bằng tiến trình Windows thật | NOT TESTED |
| ACL Windows thật | NOT TESTED |
| **Tổng thể B5** | **PARTIAL** |

## 2. Phạm vi đã hoàn thành
Kiểm tra nền tảng trên Linux thật (Python 3.9.25 / 3.11.18 / 3.12.3 / 3.13.18): import, encoding, đường dẫn Unicode và khoảng trắng, ghi nguyên tử + sao lưu + phục hồi, tiến trình bị kết thúc giữa lúc ghi (tiến trình con thật), log xoay vòng + lọc bí mật, xuất JSON/CSV, luồng B1–B4 một và nhiều subnet. Đánh giá triển khai Windows ở `DEPLOY_WINDOWS.md`.

## 3. Thay đổi mã nguồn B5 (đã có từ trước, không thay đổi thêm)
- `lnm/storage/json_store.py`: đọc BOM (utf-8-sig); từ chối tên thiết bị Windows (con, nul, com1…); tên kho luôn chữ thường; sao lưu không ghi đè khi trùng mốc thời gian; thử lại tối đa 5 lần khi `PermissionError` lúc `os.replace`.
- `lnm/core/config.py` và 3 tệp `adapters.py` (Discovery, Link Speed, Topology): đọc `utf-8-sig`.
- `lnm/core/logging_setup.py`: handler console an toàn với mã hóa hạn chế.
- Phần "thử lại khi khóa tệp" mới kiểm bằng MÔ PHỎNG trên Linux, chưa kiểm bằng khóa thật của Windows.

## 4. Gói kiểm thử Windows đã chuẩn bị (CHƯA TỪNG chạy trên Windows; chỉ rà soát tĩnh)
- `tests/test_windows_real.py` – 8 test chỉ chạy trên Windows (khóa tệp bằng tiến trình thứ hai, tên thiết bị, hoa/thường, BOM, tiến trình chết giữa lúc ghi, ACL `icacls` chỉ khi `LNM_VM_ACL_TESTS=1`).
- `tools/run_windows_vm_tests.ps1` – chạy trong VM/máy thử; tham số `-PyLauncherVersion`, `-WithAcl`, `-ResultsDir`, `-OfflineWheelDir`; mã thoát 0/1/2/3; từ chối ACL ngoài máy ảo.
- `tools/platform_probe.py` – kiểm tra nền tảng, chỉ ghi trong thư mục tạm, không dùng mạng.
- `DEPLOY_WINDOWS.md` – cấu trúc thư mục, quyền, khởi động/dừng, sao lưu, rủi ro, hướng dẫn mục 8.
- `tests/test_platform.py` – 49 test nền tảng chạy trên Linux (1 bỏ qua do chạy bằng root).

## 5. Kết quả hồi quy, mutation, bảo toàn
- Hồi quy: 890 đạt, 9 bỏ qua (Python 3.9.25 và 3.13; 3.11 và 3.12 cũng đạt 890 ở lần chạy trước). Lần chốt này không chạy lại, dùng kết quả đã có.
- Mutation phần sửa B5: 16/16 bị phát hiện. Mutation hai nhóm quy tắc B4 sửa trước đó: 31/31.
- Hash: đúng 6 file nguồn B5 khác mốc B4 (đều có chủ đích, mục 3); các file B1–B4 còn lại không đổi. `ipc_v2`: 0 lệch.
- Mốc đối chiếu hiện tại: `B5_FINAL_HASH.txt` (SHA-256 của 47 tệp `lnm`, `tests`, `tools`, `fixtures`, `config.example.json`, `DEPLOY_WINDOWS.md`). Trước B5: `/tmp/b5_baseline_hash.txt`.
- Sao lưu giữ nguyên: `CHANGELOG.md.bak_b5_start`, `_vm`, `_pkg`; `lnm_*.py.bak_b5` (6 tệp); `run_windows_vm_tests.ps1.bak_b5_pkg`; `test_windows_real.py.bak_b5_pkg`; `DEPLOY_WINDOWS.md.bak_b5_pkg`.
- CHANGELOG và đầu script ghi rõ: PowerShell script CHƯA được thực thi trên Windows.

## 6. Giới hạn chưa kiểm chứng
Mọi thứ trên Windows (10/11/Server, Python 3.9 Windows, khóa tệp thật, ACL thật, MAX_PATH, xoay vòng log nhiều tiến trình); script PowerShell chưa chạy; CSV mở bằng Excel có thể sai chữ Việt do không có BOM (chưa đổi vì làm đổi định dạng xuất đã nghiệm thu); chưa kiểm Windows Server; chưa đóng gói.

## 7. Chạy kiểm thử khi có Windows thật (VM hoặc máy thử, không dùng máy bệnh viện)
1. Chép dự án vào máy Windows 10/11 x64, cài Python 3.9 x64; nên có checkpoint VM.
2. PowerShell tại thư mục dự án: `Set-ExecutionPolicy -Scope Process Bypass` rồi `.\tools\run_windows_vm_tests.ps1 -PyLauncherVersion 3.9 -WithAcl`.
3. Lấy thư mục `results\` (env, os, machine, hash, probe, pytest, summary); đường dẫn trong đó có thể chứa tên máy/tài khoản – che trước khi chia sẻ. Test Windows bị SKIPPED nghĩa là chưa kiểm chứng.

## 8. Kết luận
**B5 = PARTIAL.** Không có thay đổi ngoài phạm vi: không sửa mã nguồn chương trình ở bước chốt, không đụng `ipc_v2`, không UI, không mạng thật, không B6.
