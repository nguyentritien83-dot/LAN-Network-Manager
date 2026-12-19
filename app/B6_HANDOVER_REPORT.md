# B6 – Báo cáo bàn giao chạy thử

## 1. Trạng thái
| Hạng mục | Trạng thái |
|---|---|
| B6 UI MVP | **ACCEPTED WITH CONDITIONS** |
| Demo/Fixture | **ACCEPTED** |
| Windows runtime (run_lnm.bat, giao diện, ps1) | **NOT TESTED** |
| Real network | **NOT TESTED** |
| Operational mode | **NOT AVAILABLE** |
| Installer | Không có (chỉ gói zip portable) |

## 2. Kết quả kiểm tra an toàn web cục bộ
Bằng chứng: `tests/test_b6_security_review.py` (25 test, đều đạt) cùng TestSecurity trong `tests/test_ui.py`.
| Yêu cầu | Kết quả | Bằng chứng |
|---|---|---|
| Chỉ bind 127.0.0.1 | ĐẠT | `server_address[0]=="127.0.0.1"`; mutation bind 0.0.0.0 bị diệt |
| Host header / origin khác | ĐẠT | Host lạ → 403; không có header `Access-Control-*` (không mở CORS); POST có Origin lạ không token → 403 |
| CSRF | ĐẠT | Cả 6 endpoint POST (profile, subnets, exclusions, run, export, shutdown) trả 403 khi thiếu/sai token; form-urlencoded không token → 403 |
| Path traversal, thư mục ngoài phạm vi | ĐẠT | `../`, `a/../../`, `..`, `/etc/passwd`, `\`, NUL, rỗng, sai kiểu, `%2e%2e`, `C:/Windows/...` → 400/404, không lộ nội dung |
| Không endpoint thực thi lệnh | ĐẠT | Quét route không có exec/cmd/shell/ping/scan…; `lnm_ui/*.py` không có subprocess, os.system, eval, exec, socket, urllib.request, pickle |
| Log/thông báo lỗi không lộ nhạy cảm | ĐẠT SAU SỬA 1 LỖI NHỎ | xem mục 3; lỗi không in Traceback |

## 3. Lỗi có bằng chứng và cách xử lý
- **Phát hiện:** nhật ký HTTP ghi cả chuỗi truy vấn của URL. Giá trị mã hoá phần trăm (`token%3Dabc…`) lọt qua bộ lọc bí mật (bộ lọc tìm `token=`). Test tái hiện lỗi đã FAIL trước khi sửa.
- **Mức độ:** thấp. Giao diện không bao giờ đặt bí mật vào URL (chỉ đường dẫn báo cáo và mã subnet).
- **Sửa tối thiểu:** `lnm_ui/server.py::log_message` bỏ chuỗi truy vấn (`?<an>`) trước khi ghi log. Không đổi hành vi nào khác. Sao lưu: `lnm_ui/server.py.bak_b6_handover`.
- **Hoàn tác:** chép `server.py.bak_b6_handover` đè lên `server.py` (và bỏ test `test_nhat_ky_http_khong_ghi_chuoi_truy_van`).
- Không sửa tệp nào khác trong B1–B6 ngoài tệp này. `tools/build_portable_zip.py` chỉ thêm báo cáo bàn giao vào danh sách đóng gói (bak: `.bak_b6_handover`).

## 4. U05/U06 – bằng chứng riêng từng lớp
Đường dẫn tải về có hai lớp: (L1) kiểm tra chuỗi (`..`, `/` đầu, `\`, NUL, sai kiểu) và (L2) `commonpath` + `isfile`.
- **L1 đứng một mình:** vô hiệu hoá L2 (ép `commonpath` luôn "hợp lệ") → mọi đầu vào tấn công vẫn bị L1 chặn với `BAD_PATH` (9 ca).
- **L2 đứng một mình:** chạy bản sao trong bộ nhớ với L1 bị cắt (`".." in rel.split("/")` bỏ đi) → `../secret_out.txt` và `a/../../secret_out.txt` (tệp thật nằm ngoài thư mục báo cáo) vẫn bị chặn 404. Ngoài ra kiểm biểu thức `commonpath` với đường dẫn thoát và thư mục anh em trùng tiền tố (`reports_evil`).
- **Kết luận:** mỗi lớp riêng đủ chặn; mutation U05/U06 sống vì hai lớp dư nhau (phòng thủ nhiều lớp), không phải lỗ hổng. Giữ nguyên mã nguồn.
- **Lưu ý còn lại (chưa kiểm chứng):** (a) `abspath` không phân giải symlink; nếu ai đó tạo symlink trong thư mục báo cáo, tệp trỏ tới có thể tải được. UI không có chức năng tạo symlink; không khai thác được từ giao diện. (b) Trên Windows, đường dẫn có ổ đĩa khác có thể làm `commonpath` ném ValueError (lúc đó trả lỗi 500 đã lọc, không lộ dữ liệu). Cả hai mục: NOT TESTED trên Windows, chưa có bằng chứng lỗi nên không sửa.

## 5. Gói portable
- `dist/LNM_B6_portable_original.zip` = gói đã báo cáo ở lần bàn giao trước; SHA256 **`c6ec26d6b23664e19b70706a5a385c24b4678373f38540bd98b66cbdbe8f7245`** — đã xác minh khớp báo cáo (`sha256sum -c`: OK). Gói này **trước** khi sửa log (mục 3).
- `dist/LNM_B6_portable.zip` = gói phát hành mới, đã gồm bản sửa log, test an toàn và báo cáo này; SHA256 xem `B6_PACKAGE_HASH.txt`. Khuyến nghị dùng gói mới.
- Kiểm nội dung gói gốc: đủ `lnm/`, `lnm_ui/` (kể cả static), `fixtures/` (4 tệp), `tests/`, `tools/`, `run_lnm.bat`, `README_B6.txt`, `DEPLOY_WINDOWS.md`, `CHANGELOG.md`, `B5_FINAL_STATUS.md`, báo cáo B6, `config.example.json`, `SHA256SUMS.txt` (mọi tệp khớp). Không có `.pyc`, `.bak`, `*.log`, thư mục dữ liệu.
- Quét credential: không có khoá riêng, API key hay mật khẩu thật; chuỗi "password/token" chỉ nằm trong mã lọc bí mật và chuỗi giả trong test.
- Dữ liệu mạng: chỉ có fixture mẫu (chủ yếu dải 10.99.0.0/24 và các dải đặc biệt dùng cho test). Đây là dữ liệu mẫu theo thiết kế; việc dải mẫu có trùng mạng bệnh viện hay không là **cần Phòng CNTT xác nhận**, em không có thông tin để khẳng định.

## 6. Hướng dẫn chạy thử (Demo/Fixture)
1. Giải nén `LNM_B6_portable.zip` vào thư mục riêng trên máy thử (không dùng máy chủ HIS). Cần Python 3.9+ (64-bit).
2. Nhấp đúp `run_lnm.bat` (không cần quyền Administrator). Script tìm Python, đặt dữ liệu tại `%LOCALAPPDATA%\LNM\data`, mở trình duyệt tại `http://127.0.0.1:8765/`.
   Chạy tay: `python -m lnm_ui --data-dir <thư mục dữ liệu> --port 8765 --open`.
3. Trên giao diện: Cài đặt/Dashboard → chọn hồ sơ fixture (1 hoặc nhiều subnet) → "Chạy quy trình" → xem Discovery, Link Speed, Topology, Cảnh báo → Báo cáo (xuất CSV/JSON vào thư mục mới) → Lịch sử.
4. Đóng: nút "Đóng ứng dụng" trên giao diện (bị từ chối khi đang chạy tác vụ), hoặc Ctrl+C ở cửa sổ lệnh.
5. Kiểm tra gói: `certutil -hashfile LNM_B6_portable.zip SHA256` (PowerShell: `Get-FileHash`), so với `B6_PACKAGE_HASH.txt`.
6. Chạy test (tùy chọn): `python -m pytest tests`.
Lưu ý: `run_lnm.bat` và giao diện **chưa từng chạy trên Windows**; kết quả lần đầu trên Windows nên báo lại để ghi nhận thành bằng chứng. Không chạy trên mạng bệnh viện; không có quét mạng/SNMP/Agent/HIS/CSDL chính thức trong ứng dụng.

## 7. Bảo toàn
- 6 file nguồn B5 và toàn bộ `lnm/**`: không đổi so với baseline B6. `ipc_v2`: 0 lệch hash. Baseline (`B6_BASELINE_HASH.txt`, `B5_FINAL_HASH.txt`) giữ nguyên; hash mới ở `B6_FINAL_HASH.txt`.
- Hồi quy sau sửa: Python 3.9.25 → 966 passed, 0 failed, 14 skipped; Python 3.13 → 971 passed, 0 failed, 9 skipped (skip: test chỉ Windows, test trình duyệt khi thiếu playwright).
