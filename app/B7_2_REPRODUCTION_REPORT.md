# B7.2 - Bao cao tai hien (CHI tai hien va phan tich; KHONG sua ma ung dung)

Pham vi duoc duyet: tai hien tests/test_ui.py::TestShutdown::test_thoat_ung_dung (that bai tren Windows: ConnectionAbortedError WinError 10053).
Khong sua server.py / do_POST / HTTP handler / bat ky ma ung dung; khong sua test cu; khong tao ZIP moi; hai goi B7 (6db83843...) va B7.1 (ead1f527...) khong doi; lnm/** va lnm_ui/** giong het trong goi B7.1 (da doi chieu tung tep).
Tep moi: tools/b7_2_repro.py (cong cu do), b7_2_evidence/ (ket qua JSON + console), tai lieu nay.

## 1. KET LUAN NGAN
- **Chua tai hien duoc** loi tren Linux: 10.940 phep thu (xem muc 3), 0 loi, tren Python 3.9/3.12/3.13, co ca tai CPU.
- **Chua co bang chung Windows** cho phep thu co kiem soat (NOT TESTED) - tool da san sang, can 1 lan chay tren Windows.
- Gia thuyet B7.1 ("may chu tra 403 truoc khi doc than yeu cau gay RST") **KHONG duoc ung ho** cho dung truong hop test dang that bai: luc dong ket noi, so byte request con chua doc o may chu = **0** (than "{}" 2 byte da nam trong bo dem cua rfile). Ma loi Windows cung la 10053 (phia may khach tu huy), khong phai 10054 (doi tac reset).
- Nguyen nhan: **CHUA XAC NHAN**. Co bang chung gian tiep nghieng ve **can thiep cuc bo/moi truong** (muc 4), nhung chua chung minh.
- **KHONG du co so xin duyet sua ma ung dung** (muc 7). W03 giu FAIL (khong ha thanh INCONCLUSIVE khi chua co bang chung doc lap).

## 2. Thiet lap
- May chu: lop that lnm_ui.server.LnmServer chay trong tien trinh cua tool (Handler/Server con chi de GHI thoi gian; hanh vi xu ly khong doi). Du lieu o thu muc tam, Demo/Fixture, chi 127.0.0.1. `protocol_version` = HTTP/1.0 (mac dinh); MAX_BODY = 65536.
- May khach: socket tho (kiem soat so lan gui, do tre, thoi diem doc). Ghi: byte gui, byte doc, dong trang thai, header (dac biet Connection), ngoai le + ma loi, thoi gian den byte dau / ket thuc, so lieu may chu (thoi diem ghi xong phan hoi, thoi diem dong socket, so byte con chua doc luc dong).
- Doi chung dung test: 2 POST lien tiep bang urllib (co token roi khong token) - `urllib_sequence_like_test`.
- Phan loai: OK / RESPONSE_THEN_RESET / PARTIAL_THEN_RESET / NO_RESPONSE (khong doc duoc dong trang thai). Khong dua vao log may chu de ket luan may khach da nhan.
- Linux 6.18 (khong co Windows trong moi truong nay). Lenh: `python tools/b7_2_repro.py --n 300 [--stress] --out <tep>`.

## 3. Ket qua (Linux)
| Lan chay | Python | So phep thu | Loi |
|---|---|---|---|
| linux_py313 | 3.13.18 | 2.460 (+300 cap urllib) | 0 |
| py312 | 3.12.3 | 2.760 (+300 cap) | 0 |
| py39 | 3.9.25 | 2.760 (+300 cap) | 0 |
| stress_313 (tai CPU) | 3.13.18 | 960 (+100 cap) | 0 |

Theo truong hop (n=300 moi lan, tru cac phep co cho cham n=20): moi truong hop deu **OK, 100%**, may khach doc du dong trang thai + noi dung, ket thuc bang EOF.

| Truong hop | Trang thai nhan | Connection header | Byte request chua doc luc dong (may chu) | Ket qua |
|---|---|---|---|---|
| 1 khong token, khong than | 403 | khong co | 0 | OK |
| 1b khong token, Content-Length 0 | 403 | khong co | 0 | OK |
| 2 khong token, than "{}" gui cung tieu de (nhu urllib) | 403 | khong co | **0** | OK |
| 2b/2c/2d than 20KB / 60KB / 1MB (1MB > MAX_BODY, may chu khong kiem kich thuoc truoc khi tu choi token) | 403 | khong co | 11.925 / 51.925 / 119.781 | OK (Linux van giao phan hoi du) |
| 3z than "{}" gui lam 2 lan, khong tre | 403 | khong co | 0 hoac 2 | OK |
| 3a/3b may khach cham 0,05s / 0,5s | 403 | khong co | 0 | OK |
| 4 gui du than, doc muon 0,3s | 403 | khong co | 0 | OK |
| 5/5b doi chung CO token (co/khong than) | 200 | khong co | 0 | OK |
| 2 POST urllib nhu test | 200 va 403 | - | - | 0 loi / 300 cap |

Sau khi dong may chu: cong **FREE** (bind that). Tien trinh khong con.
Thoi diem (mau, ms): ghi xong phan hoi 0,6-1,1; dong socket may chu ngay sau (+0,02-0,07); may khach nhan byte dau 0,7-1,1. Phan hoi luon duoc ghi xong **truoc** khi socket dong.

## 4. Kiem chung gia thuyet
| Gia thuyet | Danh gia | Co so |
|---|---|---|
| H1: 403 truoc khi doc than -> RST tren Windows | **Khong ung ho cho test dang that bai** (chua loai tru cho than lon) | Than "{}" 2 byte: may chu da doc vao bo dem (BufferedReader) nen kernel khong con byte chua doc luc dong -> khong gay RST. Chi than lon (>~8KB) de lai byte chua doc; Linux khong mat phan hoi du co ~120KB chua doc. Tren Windows chua do. |
| H2: keep-alive/tai su dung ket noi | Khong ung ho | Handler la HTTP/1.0, moi yeu cau 1 ket noi, may chu dong sau phan hoi; moi `urlopen` mo ket noi moi. |
| H3: may khach dong socket khi con du lieu chua doc | Khong ung ho | Test doc phan hoi bang urllib; log may chu khong the hien. Linux khong tai hien. |
| H4: co che shutdown dong may chu qua som | **Loai tru cho test** | Trong test, `shutdown_requested` chi la Event; may chu cua test (serve_forever trong thread) khong bi dung boi no. Server log cua test: da gui 200 roi 403. |
| H5: phan mem bao mat can thiep loopback | **Chua loai tru; bang chung gian tiep nghieng ve H5** | (a) Ca 3 test that bai deu ra WinError **10053** (phia may khach bi "software in your host machine" huy), khong phai 10054 (doi tac reset): 10 lan 10053 trong nhat ky, 0 lan nay la 10054 tai may khach. (b) Voi test duyet thu muc: may chu NHAT KY 1 lan `ConnectionResetError 10054` khi con **doc dong yeu cau dau tien** (`readline`), nghia la ket noi bi huy truoc khi yeu cau toi duoc may chu -> khong lien quan toi 403/than yeu cau. (c) Phep thu doi chung (E05 POST khong token = 403, E16 chan duyet thu muc = 400, W07/W08...) deu PASS tren cung may khi dung ket noi do ung dung/tool tao. (d) Lan chay thu nhat test nay PASS, lan hai FAIL -> gian doan. KHONG phai bang chung chung minh. |
| H6: khac biet Windows/Linux | **Chua xac dinh** | Can chay tools/b7_2_repro.py tren Windows (NOT TESTED). |

## 5. Dieu CHUA biet
- Tren Windows, truong hop nao (neu co) cho NO_RESPONSE/10053/10054 trong phep thu co kiem soat; ty le gian doan.
- Co phan mem bao mat nao tren may pilot (Windows Defender/khac) can thiep loopback hay khong (read-only: xem muc 8).

## 6. Phuong an sua (DU KIEN - chua du dieu kien xin duyet; chi de so sanh)
| Phuong an | Loi | Rui ro / luu y |
|---|---|---|
| A. Doc va bo than yeu cau co gioi han (<= MAX_BODY, dat timeout socket) truoc khi tra 403 | Khong con byte chua doc luc dong; phan hoi 403 on dinh hon voi than lon | Than rat lon -> khong doc vo han: phai dung nguong (vd. neu Content-Length > MAX_BODY thi KHONG doc, dong kem `Connection: close`); may khach cham/slowloris giu thread: bat buoc timeout nga; xu ly Content-Length sai/nhieu gia tri (request smuggling) -> tu choi 400; anh huong shutdown: thread treo co the can ctl dong cham |
| B. Tra 403 kem `Connection: close` va dong co kiem soat (shutdown SHUT_WR, doc het bo dem trong thoi han ngan roi dong) | Gan voi cach lam chuan; khong ton nhieu tai nguyen | Van can gioi han byte/thoi gian; tuong tu rui ro slow client |
| C. Khong sua mac dinh; chi ghi nhan: kiem tra phan loai moi truong (nhu W03) | Khong doi ma | Neu nguyen nhan la phan mem bao mat, sua ma khong giai quyet va co the them rui ro |
| D. Chong DoS tong quat (gioi han so ket noi dong thoi, timeout doc request) | Dang lam du A/B | Pham vi lon hon, ngoai B7.2 |
Khong co phuong an nao duoc khuyen nghi trien khai khi chua xac dinh nguyen nhan.

## 7. Dieu kien xin duyet sua (tieu chi E)
| # | Dieu kien | Dat? |
|---|---|---|
| 1 | Test tai hien on dinh | **KHONG** (0 loi/10.940 phep thu Linux; Windows chua do) |
| 2 | Xac dinh duoc nguyen nhan | **KHONG** |
| 3 | Test hoi quy bao ve hanh vi 403 | Co san (E05, tests/test_ui.py, tests/test_b6_security_review.py); chua can them |
| 4 | Kiem tra kich thuoc than va timeout | Chua (chi co kiem tra MAX_BODY cho yeu cau CO token) |
| 5 | Danh gia anh huong shutdown | Da: test khong dung may chu bang co shutdown (H4); chua danh gia cho phuong an sua |
| 6 | Phuong an rollback | Co the (khoi phuc server.py tu goi B7.1) - chua can |
=> **Chua du co so xin duyet sua ma.**

## 8. Viec can lam tiep (neu Technical Lead dong y) - chi do, khong sua
Chay MOT lan tren Windows (khong Admin, chi localhost, khong sua cau hinh):
`py -3.14 "%USERPROFILE%\Downloads\b7_2_repro.py" --n 200` roi gui tep JSON in ra cuoi man hinh (co the chay them voi `--stress`).
Tuy chon, chi doc, de loai tru/khang dinh H5 (khong doi cau hinh): `Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct | Select-Object displayName`
Tieu chi doc ket qua: neu moi truong hop OK -> khong tai hien duoc tren Windows, test that bai nghieng ve gian doan moi truong -> de xuat chay lai nhieu lan test_ui.py::TestShutdown de do ty le; neu truong hop co than lon / gui cham cho NO_RESPONSE hoac 10053/10054 -> gia thuyet H1 duoc ung ho -> moi lap de xuat sua (muc 6) kem test hoi quy.

## 9. Trang thai cac muc khac
W13: NOT TESTED (checklist 10 man hinh chua lam). W11: PASS WITH LIMITATION (khong nang len Standard User). W03: FAIL (3 failed, 997 passed). B7: PARTIAL.
