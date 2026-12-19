# B7.5 – BÁO CÁO KỸ THUẬT: CẬP NHẬT PHÂN LOẠI VÀ HOÀN THIỆN WINDOWS PILOT

Ngày: 2026-12-16 · Theo chỉ thị Technical Lead B7.5. **Trạng thái B7 tổng thể: PARTIAL.** Không tuyên bố COMPLETE hay ACCEPTED.
Phạm vi: chỉ các mục A–D của chỉ thị. Không sửa ứng dụng (`lnm/`, `lnm_ui/`), không sửa test cũ, không chạy trên mạng thật, không đụng `ipc_v2`.

## 0. Tóm tắt

| Mục | Kết quả |
|---|---|
| A. W13 | Cập nhật thành **PASS WITH LIMITATION**; bốn thao tác phụ vẫn NOT TESTED (mục 1). |
| B. KNOWN_ENV (W03) | Phân loại **đúng 4 test** theo ID chính xác, chữ ký riêng từng test. Raw pytest không đổi: 4 failed, 1015 passed, 11 skipped. **Lưu ý: test `etc/hosts-ok2` có chữ ký yếu hơn** (mục 2.3). |
| C. `run_lnm.bat` | Chọn `py -3.13` > 3.12 > 3.11 > 3.9; bỏ `py -3`. **Đã kiểm tra trên Linux (tĩnh + mô phỏng). Chưa chạy trên Windows thật.** Máy pilot (chỉ có 3.14/3.15) sẽ báo "không tìm thấy Python phù hợp", mã 3. |
| D. Lỗi hiển thị Báo cáo | Ghi vào `B7_BACKLOG.md` (BL-01); không sửa. |
| Hồi quy Linux | 3.9 / 3.11 / 3.12: 1060 passed, 14 skipped, 0 failed. 3.13: 1065 passed, 9 skipped, 0 failed. |
| Phát hiện ngoài phạm vi | **Race có sẵn** trong `TestShutdown::test_thoat_ung_dung` (BL-02). Chưa sửa; cần Technical Lead quyết định. |
| `ipc_v2`, ZIP cũ | Không đổi (mục 7). |

## 1. W13 – PASS WITH LIMITATION

- 10/10 màn hình có bằng chứng trong **Demo/Fixture** (B7.4, `B7_4_WINDOWS_PILOT_REPORT.md` mục 2), 16 ảnh chụp có hash (mục 6 của báo cáo đó). Chạy ngày 2026-12-15, Windows, Python 3.14.10.
- Bốn thao tác phụ vẫn **NOT TESTED**:
  1. Fixture 2 subnet.
  2. Xem chi tiết một node Topology.
  3. Tải CSV về máy.
  4. Chạy nhiều subnet.
- Không tuyên bố toàn bộ chức năng của 10 màn hình đã được kiểm thử.
- Bằng chứng Demo/Fixture **không** dùng để tuyên bố Operational đã hoạt động (màn Cài đặt ghi Operational: NOT AVAILABLE).
- Ghi lại trong phụ lục B7.5 của `B7_WINDOWS_PILOT_FINAL_REPORT.md` (các dòng cũ giữ nguyên để truy vết).

## 2. KNOWN_ENV – bốn test W03

### 2.1 Bốn test được phân loại (ID chính xác)
1. `tests/test_b6_security_review.py::test_tai_ve_qua_http_khong_thoat[export-x/../../../etc/passwd]`
2. `tests/test_ui.py::TestSecurity::test_tai_ve_chong_duyet_thu_muc[../../etc/passwd]`
3. `tests/test_b7_3_post_reject.py::test_GET_khong_doi_hanh_vi[/api/download?path=export-x/../../../etc/passwd-ok1]`
4. `tests/test_b7_3_post_reject.py::test_GET_khong_doi_hanh_vi[/api/download?path=../../etc/hosts-ok2]`

Phân loại: **INCONCLUSIVE – ENVIRONMENT INTERFERENCE SUSPECTED**. Đây vẫn là giả thuyết: chưa có log của Windows Defender hay Symantec; máy có cả hai được đăng ký.

### 2.2 Điều kiện áp dụng (một test chỉ được xếp ENV khi đủ cả ba)
1. ID test **khớp chính xác** một trong bốn ID trên (không khớp tiền tố, đuôi hay mẫu).
2. Test có dòng `FAILED` trong kết quả pytest.
3. **Khối lỗi của chính test đó** chứa chữ ký riêng (khớp theo tiêu đề khối, không lấy dấu hiệu của khối khác).
   - Test 1, 2, 3: một trong `ConnectionAbortedError`, `WinError 10053`, `ConnectionResetError`, `WinError 10054`.
   - Test 4: như trên, **hoặc** `AssertionError: assert (None in (400, 404))` cùng với `where None = _status(b'')`.

Mọi trường hợp khác là FAIL: lỗi 10053/10054 ở test khác; cùng ID nhưng không có chữ ký; ID gần giống (`…-ok3`, `…-ok2x`, cùng tên hàm khác tệp, `[/etc/passwd]`).

### 2.3 Phát hiện cần Technical Lead biết (test 4, `etc/hosts-ok2`)
Trong log Windows thật, test này **không** thất bại bằng `WinError`. Hàm đọc của test nuốt lỗi ngắt kết nối và trả `b''`, nên test dừng ở `AssertionError … where None = _status(b'')`. Quy tắc cũ (chỉ nhận `WinError`) sẽ không bao giờ nhận test này, nên tôi gắn chữ ký riêng "phản hồi rỗng" cho đúng test đó.
Hệ quả: chữ ký "phản hồi rỗng" **yếu hơn** chữ ký 10053, vì một lỗi thật của máy chủ trả phản hồi rỗng cho đúng đường dẫn đó cũng giống vậy. Giới hạn bù: chỉ áp dụng cho đúng ID này, và phân loại dựa vào bằng chứng B7.2/B7.3 (đường dẫn `etc/hosts` bị cắt 100% ở phía máy khách trước khi máy chủ đọc yêu cầu, kể cả với ứng dụng cũ và mới). Nếu Technical Lead muốn chặt hơn, phương án khác là bỏ test 4 khỏi danh sách; tôi không tự làm vì sẽ trái chỉ thị "đúng bốn test".

### 2.4 Raw và classified (tệp thật, Windows, Python 3.14.10, pilot B7.3)
| | Giá trị |
|---|---|
| **Raw pytest (không đổi)** | `4 failed, 1015 passed, 11 skipped in 105.04s` |
| **Classified** | `INCONCLUSIVE_ENV`; env_interference = bốn test trên; real_failures = [] |
| Công cụ cũ (trước B7.5) cùng tệp | `FAIL` (2 test B7.3 bị coi là lỗi thật) |

Công cụ in cả hai: khóa `raw` (số đếm pytest nguyên bản) và khóa `classified` (sau đánh giá, kèm `policy = B7.5-W03-GET-traversal-4-tests`); các khóa cũ vẫn có (tương thích). **Không loại test nào khỏi báo cáo**; bốn test vẫn nằm trong danh sách thất bại của raw.
Sửa kèm theo trong công cụ: bộ tách khối lỗi cũ không nhận tiêu đề rút gọn `_ ten _` (pytest dùng khi tên dài, như `…-ok1`), nên ok1 sẽ luôn bị coi là lỗi thật. Nay nhận tiêu đề rút gọn và bỏ qua dòng ngăn cách `_ _ _ _`. Khớp tiêu đề khối nay là **khớp chính xác** (trước đây khớp đuôi).

### 2.5 Test mới `tests/test_b7_5_classifier_policy.py` (18 test)
- Tập KNOWN_ENV là đúng bốn ID và có chữ ký cho từng ID; bốn ID tồn tại thật trong bộ test (thu thập bằng `pytest --collect-only`, tránh trôi ID).
- Dữ liệu thật: trích đoạn log Windows (`tests/data_b7_5/pytest_win314_b7_3_excerpt.txt`) và toàn bộ log Windows gốc: raw 4/1015/11, classified INCONCLUSIVE_ENV, đúng bốn test.
- Tính ngược: ví dụ B7.1 (2 test) vẫn phân loại như trước.
- Không mở rộng: 10053 ở test khác → FAIL (bốn test kia vẫn ENV); 5 ID gần giống → FAIL; cùng ID nhưng thiếu chữ ký → FAIL (cả ba kiểu của test 4); chữ ký ở khối khác không lan sang; không có dòng FAILED khớp số đếm → không nuốt.
- CLI: mã thoát 3, có `raw` và `classified`; công cụ không được nhắc trong mã ứng dụng.
- Hồi quy công cụ: `tests/test_b7_1_tools.py` (12 test, không sửa) vẫn đạt.
Chạy thử với công cụ cũ: cùng tệp ra FAIL; công cụ mới ra INCONCLUSIVE_ENV.

## 3. `run_lnm.bat` – chọn Python

### 3.1 Quy tắc
1. Tắt tự cài đặt của Python Install Manager mới trong tiến trình của script (`PYTHON_MANAGER_AUTOMATIC_INSTALL=0`; theo tài liệu Python cho Windows, mặc định `py` có thể tự cài; các lần thử còn đặt `<nul`).
2. Nếu có `py`: thử lần lượt `py -3.13`, `-3.12`, `-3.11`, `-3.9`; dùng bản đầu tiên chạy được.
3. Nếu không có bản nào hoặc không có `py`: thử `python` trên PATH, **chỉ nhận** 3.9 / 3.11 / 3.12 / 3.13.
4. Không có gì phù hợp: in hướng dẫn (có chuỗi `Khong tim thay Python`, giữ tương thích bài kiểm W12), **mã thoát 3**; không cài Python, không tải gói, không đổi PATH.
5. Không dùng `py -3`. Python 3.14/3.15 không được tự chọn và không được tuyên bố hỗ trợ.
6. Phần khởi chạy không đổi (`--data-dir`, biến môi trường, mã thoát 0/2/3/4), chỉ thêm hiển thị phiên bản đã chọn. Các lần kiểm tra thử và kiểm tra `>= 3.9` dùng `call`, để công cụ tự kiểm tra gọi được Python giả `.cmd`.

### 3.2 Đã kiểm tra gì (Linux, `tests/test_b7_5_launcher.py`, 26 test)
Không có `cmd.exe` hay Wine ở đây, nên:
- **Kiểm tra tĩnh:** CRLF, ASCII, không còn `py -3` trần ở dòng lệnh nào, đúng bốn phiên bản đúng thứ tự, bộ (3,9),(3,11),(3,12),(3,13), tắt tự cài đặt trước lần gọi `py` đầu tiên, không có lệnh cài/tải/nâng quyền/PowerShell, phần khởi chạy so với bản sao lưu.
- **Mô phỏng:** chạy **chính tệp `.bat`** qua một trình mô phỏng tập con lệnh cmd (chỉ đủ các lệnh tệp này dùng), 10 kịch bản:

| # | Tình huống | Kết quả mô phỏng |
|---|---|---|
| S1 | có 3.13 và 3.12 | `py -3.13` |
| S2 | nhiều bản: 3.9, 3.12, 3.14, 3.15 | `py -3.12` (bỏ qua 3.14/3.15) |
| S3 | chỉ 3.14 và 3.15 (máy pilot) | không tìm thấy, mã 3 |
| S4 | chỉ 3.9 | `py -3.9` |
| S5 | 3.11 và 3.9 | `py -3.11` |
| S6 | không có `py`; `python` = 3.12 | `python` |
| S7 | không có `py`; `python` = 3.14 | không tìm thấy, mã 3 |
| S8 | không có `py`; `python` = 3.10 (ngoài ma trận) | không tìm thấy, mã 3 |
| S9 | không có `py`, không có `python` | không tìm thấy, mã 3 |
| S10 | `py` có 3.13 và `python` = 3.12 | ưu tiên `py -3.13` |

  Thêm: có nhiều phiên bản cùng tồn tại (S2, và thử 6 bản cùng lúc: dừng ngay ở 3.13); ba bản biến thể cố ý làm sai (thêm 3.14 vào danh sách, đảo thứ tự, mở ma trận `python` thêm 3.14) đều bị phát hiện.
- **Giới hạn:** trình mô phỏng là mô hình, **không thay thế cmd.exe**; có thể sai với cú pháp cmd mà tôi không mô phỏng (ví dụ cách cmd xử lý ngoặc trong `for`).

### 3.3 Cần chạy trên Windows thật (chưa làm → **NOT TESTED**)
`tools/b7_5_launcher_selftest.py`: dùng `py` và `python` **giả** (tệp `.cmd` ghi nhật ký) trong thư mục tạm, chạy `cmd.exe` thật với PATH thu hẹp chỉ trong tiến trình con, kiểm tra cùng 10 kịch bản và rằng không bao giờ có lệnh `py -3` trần hay lệnh cài đặt. Không cần Python thật, không cài, không mạng. Lệnh: `py -3.14 tools\b7_5_launcher_selftest.py`. Trên Linux script tự từ chối (mã 2, "NOT TESTED"). **Script chính nó chưa từng chạy trên Windows**; nếu có lỗi sẽ báo FAIL chứ không báo PASS giả.
Ngoài ra W04/W12 trong `run_b7_windows_tests.ps1` gọi `run_lnm.bat`; chưa chạy lại sau B7.5.

### 3.4 Hệ quả cần quyết định
Máy pilot chỉ có 3.14.10 và 3.15.2. Sau B7.5, `run_lnm.bat` trên máy đó báo "Khong tim thay Python phu hop" và thoát mã 3 (đúng theo chỉ thị). Bộ khởi động pilot PowerShell tự chọn `py -3.14` riêng, không đổi. Muốn chạy `run_lnm.bat` trên máy pilot cần cài Python 3.13, hoặc mở rộng ma trận kiểm chứng (BL-03). Tôi không thêm cơ chế "ép dùng bản chưa kiểm chứng".

## 4. Lỗi hiển thị màn Báo cáo (backlog)
`B7_BACKLOG.md` BL-01: ba đường dẫn tệp xuất dính liền trong dòng "Đã xuất 3 tệp". **Lỗi hiển thị; chưa có bằng chứng ảnh hưởng dữ liệu.** Danh sách bên dưới hiển thị đúng ba dòng; định dạng và nội dung CSV/JSON không đổi. **Không sửa trong B7.5.**

## 5. Phát hiện ngoài phạm vi: race trong `TestShutdown` (BL-02)
Test `tests/test_ui.py::TestShutdown::test_thoat_ung_dung` kiểm tra cờ `shutdown_requested` ngay khi nhận phản hồi 200. Máy chủ (`lnm_ui/server.py` dòng 268–269) gửi phản hồi **trước**, đặt cờ **sau**, nên máy khách có thể kiểm tra khi cờ chưa được đặt.
- Linux, 3.13, CPU bận (6 tiến trình pytest song song): 15/120 và 9/60 lần fail (`assert False`, dòng 566); chạy riêng 5/5 pass; trong hồi quy đầy đủ đã gặp **một lần** fail (lần chạy đầu của B7.5, dừng ở `-x`), các lần đầy đủ sau đều đạt. Windows: 30/30 + 1 lần đạt (B7.4).
- Mã này có từ trước (không do B7.3 hay B7.5). Không sửa app hay test trong B7.5. Các lần hồi quy chính thức ở mục 6 đều 0 failed, nhưng **một lần chạy đạt không loại trừ race**.
- Quyết định cần Technical Lead: (a) đảo thứ tự trong app (đặt cờ trước khi gửi phản hồi), hoặc (b) test chờ cờ có thời hạn.

## 6. Kết quả test trước/sau

| Python | Trước B7.5 | Sau B7.5 (log trong `b7_5_evidence/after/`) |
|---|---|---|
| 3.9.25 | 1015 passed, 14 skipped (B7.3) | **1060 passed, 14 skipped, 0 failed** |
| 3.11.18 | 1015 passed, 14 skipped (B7.3) | **1060 passed, 14 skipped, 0 failed** |
| 3.12.3 | 1015 passed, 14 skipped (B7.3) | **1060 passed, 14 skipped, 0 failed** |
| 3.13.18 | 1021 passed, 9 skipped (đầu B7.5; một lần khác fail do BL-02) | **1065 passed, 9 skipped, 0 failed** |

Số test thu thập trên 3.9: 1074 = 1030 cũ + **44 mới** (18 phân loại + 26 launcher). Cột "Trước" của 3.9/3.11/3.12 là số đo gần nhất (B7.3); riêng 3.13 đo lại ở đầu B7.5. Không test cũ nào bị sửa (so hash baseline: 0 tệp test cũ đổi). 3.13 có thêm 5 test Playwright chạy được (9 skipped so với 14 ở các bản khác). Windows: không chạy lại ở B7.5 (kết quả Windows gần nhất vẫn là B7.3/B7.4).
Raw trên Windows (không đổi): `4 failed, 1015 passed, 11 skipped`; classified: INCONCLUSIVE_ENV.

## 7. Bảo toàn

- `lnm/` và `lnm_ui/` (không tính `.bak`): **giống hệt baseline**; `lnm_ui/server.py` sha256 `09c12bd84196b5db562b5f28f10ab6bc4ff56784adb63d3af34abbc4491c23c9` (không đổi).
- `ipc_v2`: kiểm tra `sha256sum -c`, **0 tệp lệch**.
- ZIP đã phát hành, **không đổi**:
  - `LNM_B7_portable.zip` `6db83843c88a45f2bdfc654fa7e662c83c137e4d4be6abfcb2b09173a54df7bb`
  - `LNM_B7_1_portable.zip` `ead1f527e0f38fdeae8759b83d9d50aa633912111fe187e2adbe6f2ebb42e191`
  - `LNM_B7_3_portable.zip` `dc884050db825038362d7da1ece80542875ac00ed0986852e9a1deeb9a0b8bb6`
  - `LNM_B6_portable.zip` `6c94ef0511445f74e62bcba0923ed7b1adaeb448dcd07afb797429431ef3114d`
  - `LNM_B6_portable_original.zip` `c6ec26d6b23664e19b70706a5a385c24b4678373f38540bd98b66cbdbe8f7245`
- Bằng chứng B7.2/B7.3/B7.4 (`b7_2_evidence/`, `b7_3_evidence/`, `b7_4_evidence/`) không bị sửa hoặc xóa; `b7_4_results_run2.zip` sha256 `d423701c66a3f4b909ba3f4bada990131ba9ea1ec19211bed335cb51892438eb`.
- Không có Operational, SNMP thật, quét mạng, kết nối bệnh viện hay phụ thuộc mới.
- Baseline trước/sau: `B7_5_BASELINE_HASH.txt` (trước khi sửa).

## 8. Tệp đã thay đổi / thêm (SHA256 đầy đủ)

| Tệp | Loại | SHA256 trước | SHA256 sau |
|---|---|---|---|
| `run_lnm.bat` | sửa | `3dfb9bb3cfcaf6016f978fd2c3b223587484641872532afa7c228ef7724fc386` | `484a49d4e8e7f5f76f125817f00c96bd73dbfe4b0cca8ecdaec06a162cb58cc6` |
| `tools/b7_classify_pytest.py` | sửa | `185976e9e16f14332eefdfcb5a91ab59708dea8dd6e1e212edb8b1b94fa6497e` | `d23005b07c029c604671383387699015789cac3ec8c8ad4c8b4ade833d41ad69` |
| `tools/build_portable_zip.py` | sửa (thêm 3 tài liệu vào gói) | `5fc760a7477bec621eca22880c1c73b0c819b2e481aec066f98264a77c57d469` | `e5897ac7913fe4c8ed1228382941d335224f9bd5f5dcfcd6200ab335de04edc0` |
| `CHANGELOG.md` | sửa (thêm cuối) | `2271099190aa147bdd7462c93e1358f89a793397559c5c69e275cb5ec7616169` | `256580b489b528b22e8c47dea56ca2ae6f5e68a165faf2cf997dbb9cb478847e` |
| `DEPLOY_WINDOWS.md` | sửa (thêm mục 11) | `4a1ffecc2eb87a777d5a2e94d0880db602b90b8653a5b8bee8f0d412709660df` | `c9f22d696667068cbc7ba850c3778002732e1abe9a20c78bef1013fb62ed2b9c` |
| `B7_WINDOWS_PILOT_FINAL_REPORT.md` | sửa (phụ lục B7.5) | `012dd470d595b655718fbc3ef9e9741875de5382104be1d4ee5d33a86024f029` | `8dc41f5f0994b277f9d611e101a043408becd1a5143125b7530dcf2211543cbb` |
| `tests/test_b7_5_classifier_policy.py` | mới | – | `01480543f1a07d8305f13c486168eb65d48b010ca9f77870cabe169a25acf4b6` |
| `tests/test_b7_5_launcher.py` | mới | – | `815076634b69fe00da7a3b99583acfbed32d89ed4deb9ce6c63568274d175a63` |
| `tests/data_b7_5/pytest_win314_b7_3_excerpt.txt` | mới (trích log Windows thật) | – | `4bbc76333d10b44af4771fbac9a8ec28f5b1056d1c89b7dfa4fecc3e52360965` |
| `tools/b7_5_launcher_selftest.py` | mới | – | `74fd65ced7b28bebc223db2dca321247f75bb6821a6142ccc6a882c9ca85b437` |
| `B7_BACKLOG.md` | mới | – | `26f7c6a37661e25f3beff2778769c609b380060cbf8eca5ca73ed59d02261613` |
| `B7_5_BASELINE_HASH.txt` | mới | – | `994e17baf08266465d24c9e0d7a82fb59bd9dd071968901bcd1b263faf64cdc4` |

Sao lưu (`.bak_b7_5`): `run_lnm.bat`, `tools/b7_classify_pytest.py`, `tools/build_portable_zip.py`, `CHANGELOG.md`, `DEPLOY_WINDOWS.md`, `B7_WINDOWS_PILOT_FINAL_REPORT.md`.
**Hoàn tác:** chép đè từng tệp `.bak_b7_5` về tên gốc và xóa các tệp "mới" ở bảng trên; gói cũ (`LNM_B7_3_portable.zip`) vẫn nguyên, có thể dùng lại.

## 9. Gói mới
Gói riêng, không ghi đè gói cũ: `dist/LNM_B7_5_portable.zip`. SHA256 và kết quả kiểm tra sau khi giải nén ghi ở `B7_5_PACKAGE_HASH.txt` (tách riêng vì gói chứa báo cáo này nên không tự ghi hash của chính nó).

## 10. Trạng thái sau B7.5

| Hạng mục | Trạng thái |
|---|---|
| W03 | INCONCLUSIVE – ENVIRONMENT INTERFERENCE SUSPECTED (4 test được duyệt; chưa có log AV/Defender) |
| W11 | PASS WITH LIMITATION (không đổi) |
| W13 | **PASS WITH LIMITATION** (10/10 màn Demo/Fixture; 4 thao tác phụ NOT TESTED) |
| `run_lnm.bat` mới | Kiểm tra Linux (tĩnh + mô phỏng) PASS; **Windows thật: NOT TESTED** |
| B7 | **PARTIAL** |

## 11. Việc cần Technical Lead quyết định
1. Chấp nhận (hoặc siết lại) chữ ký yếu hơn của test `etc/hosts-ok2` (mục 2.3).
2. BL-02: cách xử lý race `TestShutdown` (đảo thứ tự trong app hoặc chờ cờ trong test).
3. BL-03: máy pilot chỉ có 3.14/3.15; cài Python 3.13 hay mở rộng ma trận.
4. Cho chạy `tools\b7_5_launcher_selftest.py` trên Windows (không cần Python thật, không cài gì) để có bằng chứng cmd.exe thật cho `run_lnm.bat`.

Dừng tại đây, chờ Technical Lead duyệt.
