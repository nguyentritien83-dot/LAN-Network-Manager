LAN Network Manager (LNM) - B6 MVP (Demo/Fixture)
=================================================
Trang thai trung thuc: giao dien da duoc kiem thu tren Linux (Python 3.9-3.13) va Chromium. WINDOWS: NOT TESTED.
Day KHONG phai bo cai dat (installer). Chi chay du lieu mau (fixture); khong quet mang, khong ket noi switch/router/HIS.

Chay:
 1. Cai Python 3.9 tro len (64-bit) tu python.org (khong can quyen Administrator neu cai cho nguoi dung hien tai).
 2. Giai nen goi vao thu muc ngan, vi du C:\LNM\app (khong dung thu muc bao ve nhu Program Files).
 3. Bam doi run_lnm.bat. Trinh duyet mo http://127.0.0.1:8765/.
 4. Man hinh "Subnet / dai IP": chon fixture -> "Chay quy trinh" -> xem Discovery / Link Speed / Topology / Canh bao -> "Bao cao".
Dong: "Cai dat" -> "Thoat ung dung", hoac Ctrl+C trong cua so lenh.
Du lieu/nhat ky/bao cao: %LOCALAPPDATA%\LNM\data (doi bang bien LNM_DATA_DIR hoac --data-dir).
Kiem tra goi: so SHA256SUMS.txt voi tep da giai nen. Kiem thu tren Windows: xem DEPLOY_WINDOWS.md muc 8 (tools\run_windows_vm_tests.ps1).
