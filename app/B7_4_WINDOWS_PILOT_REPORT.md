# B7.4 – BÁO CÁO BẰNG CHỨNG WINDOWS PILOT

Ngày: 2026-12-15 · Người thực hiện: Claude (theo chỉ thị Technical Lead B7.4) · Người chạy trên Windows: Nguyễn Trí Tiến
Phạm vi: chỉ thu thập bằng chứng. **Không sửa mã ứng dụng**, không đổi cấu hình bảo mật/mạng, không chạy trên mạng thật, không nâng cấp test INCONCLUSIVE.
Gói được kiểm: `LNM_B7_3_portable.zip` sha256 `dc884050db825038362d7da1ece80542875ac00ed0986852e9a1deeb9a0b8bb6` (không đổi).
Công cụ thu thập: `b7_4_windows_collect_v2.py` sha256 `fd6b2255944f506c39a3ea9008c9840fce6c26ceb96bccff3e123c9f9af1b0a2` (anh Tiến đã đối chiếu hash trên Windows; trùng với `script_sha256` trong `summary.json`).
Môi trường: Windows (win32), Python 3.14.10, pytest 9.2.0 trong `.venv_py3.14` của bộ pilot; tài khoản `kimsoisoi`.

## 0. Tóm tắt trạng thái

| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| (a) TestShutdown lặp 30 lần | **30/30 PASS** | Tỷ lệ PASS 100% (30/30), FAIL 0, INCONCLUSIVE 0. Không phải bằng chứng ổn định dài hạn. |
| W13 – 10 màn hình | **10/10 màn có bằng chứng, PASS (Demo/Fixture)** | 2 thao tác phụ NOT TESTED; 1 lỗi trình bày nhỏ. Đề xuất: PASS WITH LIMITATION – chờ Technical Lead. |
| W11 – Standard User | **PASS WITH LIMITATION (giữ nguyên)** | Không phải Standard User; chạy không nâng quyền. Standard User thật chưa được chứng minh. |
| (d) Truy vết hash B7.3 | `server.py`: **KHỚP**; JSON 105131: **ĐÃ CÓ, KHỚP hash** | Xem mục 4. |
| W03 | **INCONCLUSIVE / NOT ACCEPTED (giữ nguyên)** | Không có bằng chứng mới. |
| B7 | **PARTIAL (giữ nguyên)** | Không tuyên bố COMPLETE/ACCEPTED. |

## 1. Kết quả 30 lần TestShutdown trên Windows

Lệnh: `py -3.14 b7_4_windows_collect_v2.py` (chế độ mặc định). Thư mục kết quả trên máy anh Tiến: `C:\Users\PA\LNM_B7_4\20261215_154230\`. Tổng thời gian 15:42:30 → 15:44:09 (+07:00).

Mỗi lượt gồm hai phần độc lập, mỗi phần là một tiến trình riêng:
1. `pytest tests/test_ui.py::TestShutdown::test_thoat_ung_dung` bằng Python có pytest (`.venv_py3.14`), không cài thêm gì.
2. Khởi động ứng dụng thật trên cổng 18765, gửi lệnh `--shutdown-only` qua `tools/b7_e2e_smoke.py`, kiểm tra mã thoát của ứng dụng và kiểm tra cổng bằng `tools/b7_port_check`.

Điều kiện dừng sớm (cổng còn IN_USE, phải kill tiến trình, 3 lượt liên tiếp không sạch, thiếu pytest) **không được kích hoạt**; cả 30 lượt chạy hết.

| # | Bắt đầu | Kết thúc | Test (pytest) | rc | Thoát app | Cổng sau | Kết quả |
|---|---|---|---|---|---|---|---|
| 01 | 15:42:31.848 | 15:42:37.156 | 1 passed in 2.97s | 0 | exit 0 | FREE | PASS |
| 02 | 15:42:37.156 | 15:42:41.877 | 1 passed in 2.39s | 0 | exit 0 | FREE | PASS |
| 03 | 15:42:41.877 | 15:42:46.292 | 1 passed in 2.17s | 0 | exit 0 | FREE | PASS |
| 04 | 15:42:46.292 | 15:42:49.337 | 1 passed in 0.85s | 0 | exit 0 | FREE | PASS |
| 05 | 15:42:49.337 | 15:42:52.445 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 06 | 15:42:52.446 | 15:42:55.555 | 1 passed in 0.87s | 0 | exit 0 | FREE | PASS |
| 07 | 15:42:55.555 | 15:42:58.680 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 08 | 15:42:58.681 | 15:43:01.785 | 1 passed in 0.85s | 0 | exit 0 | FREE | PASS |
| 09 | 15:43:01.785 | 15:43:04.898 | 1 passed in 0.87s | 0 | exit 0 | FREE | PASS |
| 10 | 15:43:04.898 | 15:43:08.015 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 11 | 15:43:08.016 | 15:43:11.093 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 12 | 15:43:11.093 | 15:43:14.161 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 13 | 15:43:14.161 | 15:43:17.263 | 1 passed in 0.87s | 0 | exit 0 | FREE | PASS |
| 14 | 15:43:17.263 | 15:43:20.354 | 1 passed in 0.85s | 0 | exit 0 | FREE | PASS |
| 15 | 15:43:20.355 | 15:43:23.414 | 1 passed in 0.85s | 0 | exit 0 | FREE | PASS |
| 16 | 15:43:23.414 | 15:43:26.501 | 1 passed in 0.88s | 0 | exit 0 | FREE | PASS |
| 17 | 15:43:26.501 | 15:43:29.567 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 18 | 15:43:29.568 | 15:43:32.631 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 19 | 15:43:32.631 | 15:43:35.738 | 1 passed in 0.85s | 0 | exit 0 | FREE | PASS |
| 20 | 15:43:35.739 | 15:43:38.816 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 21 | 15:43:38.816 | 15:43:41.917 | 1 passed in 0.87s | 0 | exit 0 | FREE | PASS |
| 22 | 15:43:41.917 | 15:43:44.983 | 1 passed in 0.85s | 0 | exit 0 | FREE | PASS |
| 23 | 15:43:44.983 | 15:43:48.096 | 1 passed in 0.87s | 0 | exit 0 | FREE | PASS |
| 24 | 15:43:48.096 | 15:43:51.282 | 1 passed in 0.89s | 0 | exit 0 | FREE | PASS |
| 25 | 15:43:51.282 | 15:43:54.347 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 26 | 15:43:54.347 | 15:43:57.386 | 1 passed in 0.84s | 0 | exit 0 | FREE | PASS |
| 27 | 15:43:57.386 | 15:44:00.400 | 1 passed in 0.85s | 0 | exit 0 | FREE | PASS |
| 28 | 15:44:00.400 | 15:44:03.411 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 29 | 15:44:03.411 | 15:44:06.520 | 1 passed in 0.86s | 0 | exit 0 | FREE | PASS |
| 30 | 15:44:06.520 | 15:44:09.572 | 1 passed in 0.85s | 0 | exit 0 | FREE | PASS |

**Tổng hợp (theo `summary.json`):** runs 30; test PASS 30; app shutdown PASS 30 (exit 0); cổng FREE sau 30/30; 30/30 lượt "clean".
Tỷ lệ: PASS 30/30 = 100%; FAIL 0/30; INCONCLUSIVE 0/30.

**Giới hạn của kết quả này**
- 30 lượt chạy liên tiếp trong khoảng 1 phút 40 giây trên một máy, một phiên đăng nhập. **Không phải ổn định dài hạn**, không phải kiểm thử tải.
- Lượt 1–3 chậm hơn (2,9–3,7 s) do khởi động nguội; từ lượt 4 ổn định khoảng 1,5 s. Đây là nhận xét, không có kết luận nguyên nhân.
- "Không tiến trình sót" được xác nhận gián tiếp qua mã thoát 0 của ứng dụng và cổng FREE; script không liệt kê tiến trình. Không có lượt nào phải kill tiến trình.
- Ngày 2026-12-15 15:37 có **lần chạy đầu tiên** (`20261215_153706`) với tất cả 30 lượt pytest báo rc=1 trong ~0,0–0,1 s vì "No module named pytest" (Python 3.14 toàn cục không có pytest). Lỗi nằm ở **công cụ**, không ở ứng dụng. `summary.json` của lần đó ghi nhãn `FAIL 30` là **nhãn sai của script v1**; phân loại đúng là **INCONCLUSIVE – lỗi công cụ, không tính vào tỷ lệ**. Phần ứng dụng của lần đó vẫn hợp lệ (30/30 khởi động/thoát, exit 0, cổng FREE) nhưng chỉ ghi nhận, không dùng làm bằng chứng test. Bằng chứng giữ nguyên tại `b7_4_evidence/run1_20261215_153706_pytest_invalid/` và bản sao trong gói run2. Script v2 đã sửa (chọn Python có pytest; nhận FAIL chỉ khi log có "1 failed").

## 2. W13 – kiểm tra thủ công 10 màn hình (Demo/Fixture, localhost)

Phiên: `C:\Users\PA\LNM_B7_4\20261215_154629_w13\` (15:46:29 → 15:58:43). Ứng dụng chạy `--open` trên Demo/Fixture, cổng 18765. Kết thúc bằng nút "Thoát ứng dụng": **mã thoát 0, cổng sau khi thoát FREE**.
Bằng chứng: 16 ảnh Win+PrtScn thật (sao chép vào `w13_screens/`, có sha256 ở mục 6), thêm ảnh anh Tiến dán trực tiếp trong chat cho từng màn (cùng nội dung).
**Mọi dữ liệu là fixture (MAC mẫu `02:00:…`, mốc 2026-12-01). Không dùng để kết luận chức năng Operational.**

| # | Màn hình | Kết quả | Giờ chụp | Ảnh bằng chứng | Ghi chú |
|---|---|---|---|---|---|
| 1 | Tổng quan | **PASS** | 15:47:55 | `Screenshot 2026-12-15 154754.png` | Huy hiệu Demo/Fixture, "Chưa chạy", đủ 10 mục menu; "NOT AVAILABLE" khi chưa chọn fixture là hành vi thiết kế. |
| 2 | Subnet / dải IP | **PASS** | 15:49:05, 15:49:07, 15:49:17 | `Screenshot (14)`, `(15)`, `2026-12-15 154917.png` | Fixture 1 subnet `10.99.0.0/24` đã chọn ("Đã chọn — áp dụng lại"); danh sách có 1 dòng, "Dữ liệu fixture: CÓ". Fixture 2 subnet **không được thử**. |
| 3 | Chạy quy trình | **PASS** | 15:51:12, 15:51:30 | `Screenshot 2026-12-15 155111.png`, `Screenshot (16)` | Run `run-20261215T155101681850` SUCCESS, 15:51:01, subnet RUN / COMPLETE; huy hiệu "Tác vụ: SUCCESS". |
| 4 | Discovery | **PASS** | 15:52:12, 15:52:15, 15:52:24 | `Screenshot (17)`, `(18)`, `2026-12-15 155224.png` | ACTIVE 4, LIKELY_IN_USE 2, POSSIBLY_FREE 0, UNKNOWN 248, EXCLUDED 0, CONFLICT 0 (tổng 254); `adapter=fixture`; freshness STALE (đúng dữ liệu cũ). |
| 5 | Link Speed | **PASS** | 15:52:55 | `Screenshot 2026-12-15 155254.png` | Tổng 6 dòng khớp bộ đếm (100 Mbps 1, 1000 Mbps 1, OTHER 1, UNKNOWN 3); các UNKNOWN có lý do (PORT_MULTI_MAC, NO_MAC, PORT_ROLE_UPLINK). Thông báo Windows của Chrome che một phần ô thời điểm dòng cuối; nội dung vẫn đọc được. |
| 6 | Topology | **PASS** (phần hiển thị) | 15:53:17 | `Screenshot 2026-12-15 155317.png` | Sơ đồ đủ ba kiểu nét (CONFIRMED/LIKELY/INSUFFICIENT_EVIDENCE); "Loop: NOT_EVALUATED". **Bấm một nút để xem chi tiết: NOT TESTED** (không có ảnh). |
| 7 | Trung tâm cảnh báo | **PASS** | 15:55:46 | `Screenshot 2026-12-15 155546.png` | CRITICAL 0, WARNING 1 (`INPUT_STALE_AT_CREATION`), INFO 2 (`DATA_GAP_NOT_PROVIDED`, `DATA_GAP_NOT_READ`); khớp bảng. |
| 8 | Báo cáo | **PASS** (xuất); tải về **NOT TESTED** | 15:56:40 (trước), 15:57:22 (sau) | `Screenshot 2026-12-15 155640.png`, `…155722.png` | Trước: "NOT AVAILABLE". Sau khi xuất: "Đã xuất 3 tệp" – `steps.csv` 359 B, `issues.csv` 153 B, `devices.csv` 1186 B, thư mục `export-20261215T155716076278`. **Lỗi trình bày nhỏ:** dòng liệt kê 3 đường dẫn dính liền không có dấu ngăn cách. Chưa có bằng chứng bấm tải tệp về máy. |
| 9 | Lịch sử chạy | **PASS** | 15:57:56 | `Screenshot 2026-12-15 155756.png` | 1 run SUCCESS khớp màn 3; snapshot `int-10_99_0_0_24-20261215T155101+0700` COMPLETE khớp màn 5. "Snapshot nhiều subnet": NOT AVAILABLE (chưa chạy nhiều subnet – **NOT TESTED**). |
| 10 | Cài đặt | **PASS** | 15:58:21 | `Screenshot 2026-12-15 155821.png` | Phiên bản `B6-mvp`, Demo/Fixture, Cho phép mạng=false, Chỉ đọc=true. "Chế độ vận hành → Operational: NOT AVAILABLE, chưa được nghiệm thu, không tự bật". Thư mục dữ liệu nằm trong thư mục kết quả B7.4. Nút "Thoát ứng dụng" hoạt động (xem mã thoát 0 ở trên). |

**Tổng:** PASS 10/10 màn (Demo/Fixture); FAIL 0; NOT TESTED 0 ở cấp màn hình.
**Thao tác phụ NOT TESTED:** (i) Fixture 2 subnet; (ii) bấm chi tiết nút/liên kết trên Topology; (iii) tải tệp CSV về máy; (iv) chạy nhiều subnet.
**Lỗi nhỏ ghi nhận (không sửa trong B7.4):** hiển thị 3 liên kết xuất báo cáo dính liền (màn 8). Đề nghị Technical Lead quyết định xử lý ở bước sau.
**Lưu ý công cụ:** `summary.json` của W13 liệt kê 32 mục ảnh nhưng thực tế 16 tệp khác nhau (cùng tệp được thấy ở hai đường dẫn, trùng sha256); số tệp thật là 16.
**Lưu ý riêng tư:** ảnh (14)–(18) chụp toàn màn hình, có thanh tab và thanh tác vụ của anh Tiến; không thấy mật khẩu/token. Nên xem lại trước khi chia sẻ ngoài nhóm.
**Kết luận W13:** có bằng chứng thật cho 10/10 màn hình ở chế độ Demo/Fixture. Đề xuất ghi **PASS WITH LIMITATION** (chỉ chứng minh giao diện hiển thị và các thao tác nêu trên trên Windows; không chứng minh Operational). Quyết định cuối thuộc Technical Lead.

## 3. W11 – bằng chứng Standard User

Lệnh đã chạy trên Windows (file lưu trong `20261215_154230\w11_*.txt`):

| Câu hỏi | Bằng chứng | Kết luận |
|---|---|---|
| Phiên có nâng quyền không? | PowerShell `IsInRole(Administrator)` → `IsElevated=False`; mức toàn vẹn `Medium Mandatory Level` | **Không nâng quyền** |
| Tài khoản có thuộc nhóm Administrators không? | `net localgroup Administrators` liệt kê `Administrator` và `kimsoisoi` (tài khoản đang chạy) | **Là thành viên Administrators** |
| SID Administrators trong token đang Enabled hay Deny-only? | `whoami /groups`: `BUILTIN\Administrators` S-1-5-32-544 = "Group used for deny only"; `S-1-5-114` (Local account and member of Administrators group) = "Group used for deny only" | **Deny-only** (token đã lọc UAC) |

Danh sách quyền (`whoami /priv`) chỉ có 6 quyền thường, không có quyền quản trị bật sẵn.
**Kết luận:** ứng dụng chạy được khi **không nâng quyền** (token lọc UAC của một tài khoản thuộc Administrators). Đây **không phải** tài khoản Standard User thật. W11 **giữ PASS WITH LIMITATION**. Để chứng minh Standard User cần chạy lại bằng một tài khoản không thuộc Administrators; chưa làm vì ngoài phạm vi (không tạo tài khoản, không đổi cấu hình hệ thống).

## 4. Truy vết hash B7.3

| Mục | Giá trị | Kết quả |
|---|---|---|
| `lnm_ui/server.py` trong gói `LNM_B7_3_portable.zip` | `09c12bd84196b5db562b5f28f10ab6bc4ff56784adb63d3af34abbc4491c23c9` | – |
| `server.py` tại `run_20261215_104433\work\…\LNM_B7_3` (thư mục chạy `b7_2_repro` 105131) | `09c12bd8…c23c9` | **KHỚP** |
| `server.py` tại `run_20261215_104433\Phần mềm LNM thử\LNM_B7_3` | `09c12bd8…c23c9` | **KHỚP** |
| `server.py` tại 2 thư mục `run_20261215_103500` | `09c12bd8…c23c9` | **KHỚP** |
| `tools/b7_2_repro.py` trong gói và tại cả 4 thư mục | `000debe0bb23fd5c8a321d36a11fa5a7dee3e2e0411b2176c9d246252ed3f40a` | **KHỚP** |
| JSON kết quả `20261215_105131\results_py3.14.json` (19 269 byte) | sha256 `908c1aad301d873ab9628130c38b9ae52ae76ae92bcdb82263f35cdd1977b569`; trường `script_sha256` bên trong = `000debe0…` | **ĐÃ CÓ** (lấy từ `LNM_B7_2_Repro_copy`, không dựng lại); hash tính lại ở đây trùng hash ghi trên Windows |
| JSON gốc B7.2 `20261215_071837\results_py3.14.json` | `4f6ffb4f3e13c349cf598bcbf17f3c8b5db04c94fe5018e83c8026d1db9875c8` | KHỚP với bản đã lưu trước đó |

Điểm chính từ JSON 105131 (trên B7.3): slow body 40/40 OK; two-sends (3z) 200/200 OK; 1 MB: 198 OK + 2 `RESPONSE_THEN_RESET` (máy khách đã nhận đủ phản hồi rồi mới bị reset); hai POST urllib liên tiếp 0 lỗi/200 cặp; phản hồi từ chối có `Connection: close`. Khoảng trống về `server.py` đã đóng. Không có JSON nào bị dựng lại.

## 5. Giới hạn và bằng chứng còn thiếu

1. Chỉ một máy Windows, một tài khoản, một phiên; Python 3.14.10. Python 3.15.2 (mặc định của `py -3`) **chưa kiểm**; `run_lnm.bat` dùng `py -3` nên có thể chạy 3.15.2 – cần Technical Lead xử lý ở bước sau.
2. Standard User thật: **chưa chứng minh** (mục 3).
3. W03: hai test GET `../etc/passwd` / `etc/hosts` vẫn bị cắt ở phía máy khách (WinError 10053/10054) trước khi máy chủ đọc yêu cầu; nghi nhiễu môi trường (Defender/Symantec đăng ký trên máy) **chỉ là giả thuyết, chưa có log**. B7.4 không đổi gì ở đây. Phân loại: **INCONCLUSIVE – ENVIRONMENT INTERFERENCE SUSPECTED**. Công cụ `tools/b7_classify_pytest.py` chưa cập nhật KNOWN_ENV cho 2 test mới – **chờ Technical Lead duyệt**.
4. W13: chỉ Demo/Fixture; 4 thao tác phụ NOT TESTED (mục 2); không có bằng chứng Operational.
5. 30 lượt TestShutdown: thời gian ngắn, không phải ổn định dài hạn.
6. Chưa kiểm trên Windows: chạy không có Python (bản đóng gói độc lập), cổng bận trên Windows thật, nhiều người dùng, ổ mạng.

## 6. Danh mục bằng chứng (không sửa, không xóa)

- `b7_4_evidence/b7_4_results_run2.zip` sha256 `d423701c66a3f4b909ba3f4bada990131ba9ea1ec19211bed335cb51892438eb`
- `b7_4_evidence/run2_20261215_154230_w13/20261215_154230/` (30 lượt: `iter_NN_pytest.txt`, `iter_NN_app.txt`, `iter_NN_shutdown.json`, `w11_*.txt`) – `summary.json` sha `0c30dac079ff7ba0b9d8c56361ec1af6949b80694d85274b262c8fc5083fe7a1`, `console.txt` sha `68ee1c1f235c2052aeb72a542686b7607527c418f6f4d8dc4e747af4a3c772c0`
- `…/20261215_154629_w13/` – `summary.json` sha `28753cc0042593e4a1e93ca5f97a7024db7af99dc5d6b001c0211a549f721001`, `console.txt` sha `16f9c3727e26923046bd69ba6777787849eeb0c15a4396a8acd3371fff2ff383`
- `…/20261215_153706/` (lần chạy đầu, pytest thiếu – INCONCLUSIVE công cụ) `summary.json` sha `e77305f42a5be596dea59781bdb36aff8fb5851304f709aa4d2d81d97ef9c2b3`
- `b7_4_evidence/run1_20261215_153706_pytest_invalid/` (bản sao lần đầu, đã lưu trước)

Ảnh W13 (sha256):
```
6f566b503efe412f29cb6fbf3107de091fcb4cc2a9fd685b47ce6e8f7f46e304  Screenshot (14).png
c28864beeb3007d36ca82a0b9e72b7791b9a4abe9614f87afdea0b5754c4f629  Screenshot (15).png
3c28c3ca9e72b52e7d0bd0ae6a5e192eef5c7f69017d41920a6663363aba27c1  Screenshot (16).png
e6733bf9d12c868179caac32b4082ca41fd8ddbb95a526c61dddfb93dbdbf9e2  Screenshot (17).png
c662cd05a7823debbcc1578a95a380d503a5c32b3167f26facf0c49520aacd27  Screenshot (18).png
26f7a2c93a42c604bfe2f305c59ea8ccbb514e9289bf5730f19331e871b82fe3  Screenshot 2026-12-15 154754.png
a0420e3902e2c657873c1254ba80efdf3202a8e52dc74dbb4c34204118fe0941  Screenshot 2026-12-15 154917.png
ba45aab9cd9e9644e05df33b14394d81087eaab8edc1ab06ea85eabc00980ab7  Screenshot 2026-12-15 155111.png
2d5abcb2e632d58d18e6a77c88174e36254b5530ef376f57307a15eea63ff8d2  Screenshot 2026-12-15 155224.png
3fa8dafc691164d2f5246a9c4ef5198ba14dbed110cdb5964d88dbedba3498af  Screenshot 2026-12-15 155254.png
6fa983be9b36b07bcd32217faa7e931a24ee2ff8f6f70a00b49c50f610242600  Screenshot 2026-12-15 155317.png
b439968a7acc8e75999aeced45f0076c4a8710c3c88d728960848301f45fd497  Screenshot 2026-12-15 155546.png
8534fa3bfafda2f5ddad89669701785bd1c2daa84168f0d1b5f9d2efbefea498  Screenshot 2026-12-15 155640.png
364a062fbe82a157cae3c581ecb3402c482ba8e57d56f0a263d495ae9e28582e  Screenshot 2026-12-15 155722.png
4fd68c5d776db931942136d1b2e13f4a77f4d5ad11636a6fed527a93642c8dc9  Screenshot 2026-12-15 155756.png
349403fc39a6165125b86ca4023ec9101f49eb1a9e55124fb16f47db52a74dfe  Screenshot 2026-12-15 155821.png
```

Bằng chứng B7.2/B7.3 (`b7_2_evidence/`, `b7_3_evidence/`), ba ZIP đã phát hành và `ipc_v2` không bị thay đổi trong B7.4 (xem mục 7).

## 7. Tuân thủ ràng buộc

Không sửa mã ứng dụng (`lnm/`, `lnm_ui/`); chỉ thêm công cụ `tools/b7_4_windows_collect.py` và thư mục bằng chứng. Không quét mạng thật, không đổi cấu hình bảo mật/mạng, không động `ipc_v2`, không dùng dữ liệu thật/HIS, không Operational Mode, không phụ thuộc mới, không đổi test cũ, không ghi đè ZIP đã phát hành.

## 8. Trạng thái cuối B7.4

- **TestShutdown 30 lượt:** 30 PASS / 0 FAIL / 0 INCONCLUSIVE (không phải ổn định dài hạn).
- **W03:** INCONCLUSIVE – NOT ACCEPTED (không đổi).
- **W11:** PASS WITH LIMITATION (không đổi; Standard User chưa chứng minh).
- **W13:** 10/10 màn có bằng chứng PASS ở Demo/Fixture; đề xuất PASS WITH LIMITATION, chờ Technical Lead.
- **B7:** **PARTIAL**. Không tuyên bố COMPLETE hoặc ACCEPTED.

Dừng tại đây, chờ chỉ đạo của Technical Lead.
