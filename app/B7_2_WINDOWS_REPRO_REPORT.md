# B7.2 - Bao cao tai hien tren Windows that (CHI do; KHONG sua ma ung dung)

- Script: b7_2_repro.py (nguoi dung chay ban "b7_2_repro_v2.py") SHA256 f63d51b0bd16cf176e78486a018577006240f01b7d7beed37e733015d7009b4a (script tu in hash luc chay: khop).
- Moi truong: Windows 11 Pro 10.0.26200 64-bit; Python 3.14.10; phien nguoi dung khong nang quyen; chi 127.0.0.1.
- Lenh: `py -3.14 "%USERPROFILE%\Downloads\b7_2_repro_v2.py" --n 200` (khong --stress). Lan chay: 20261215_071837.
- Phan mem diet virus dang ky (doc bang CIM, chi doc): Windows Defender, Symantec Endpoint Protection.
- Bang chung: b7_2_evidence/windows_20261215_071837/results_py3.14.json va results_py3.14_console.txt (tep goc tu b7_2_results.zip, da doi chieu: khop man hinh nguoi dung dan lai b7_2_evidence/windows_console_paste_20261215_0718.txt).
- Khong sua: server.py, do_POST, handler, test cu, goi B7/B7.1. Khong chay --stress.

## 0. DINH CHINH bao cao Linux B7_2_REPRODUCTION_REPORT.md
Bao cao truoc coi truong hop "2 (than gui cung tieu de)" la cach urllib gui. **Sai**: http.client gui tieu de va than bang HAI lan send() rieng (da doc ma nguon `_send_output`). Mo hinh dung cua urllib la truong hop **3z** (hai lan gui lien tiep, khong tre). Ket luan "H1 khong duoc ung ho" o ban Linux la do mo hinh sai va do tren Linux khong mat phan hoi; thay bang ket luan o muc 4 duoi day. (Bao cao Linux giu nguyen de luu vet.)

## 1. Ket qua theo tinh huong (Windows)
| Tinh huong | So lan | Ket qua | Loi may khach |
|---|---|---|---|
| 1 POST khong token, khong than | 200 | OK 200 | - |
| 1b khong token, Content-Length 0 | 200 | OK 200 | - |
| 2 khong token, than "{}" cung 1 lan gui | 200 | OK 200 | - |
| 2b/2c than 20KB / 60KB cung 1 lan gui | 200 + 200 | OK 200/200 moi loai | - (do `unread`=0 tren Windows khong tin cay: peek tra loi coi nhu 0) |
| 2d than 1MB (>MAX_BODY) cung 1 lan gui | 200 | OK 132; RESPONSE_THEN_RESET 67; NO_RESPONSE 1 | 10053 x67, 10054 x1; byte chua doc luc may chu dong = 130.908 |
| **3z** than "{}" gui lam 2 lan, khong tre (= urllib) | 200 | OK 198; **NO_RESPONSE 2 (1%)** | 10053 x2 |
| **3a** than gui cham 0,05s | 20 | **NO_RESPONSE 20/20 (100%)** | 10053 x20 |
| **3b** than gui cham 0,5s | 20 | **NO_RESPONSE 20/20 (100%)** | 10053 x20 |
| 4 gui du than, doc muon 0,3s | 20 | OK | - |
| 5 / 5b doi chung CO token (co/khong than) | 200 + 200 | OK 200 | - |
| 2 POST urllib lien tiep (nhu test) | 200 cap | 200 va 403, 0 loi | - |
| GET /api/state (hop le) | 100 | OK | - |
| GET `export-x/../../../etc/passwd` | 100 | **NO_RESPONSE 100/100** | 10053 **khi gui (send)** |
| GET `../../etc/passwd` | 100 | NO_RESPONSE 100/100 | 10053 khi gui |
| GET `..%2f..%2f..%2fetc%2fpasswd` | 100 | NO_RESPONSE 100/100 | 10053 khi gui |
| GET `../../etc/hosts` | 100 | NO_RESPONSE 100/100 | **10054** (khong phai 10053) |
| GET `export-x/../../../zzz/qqq` (doi chung cung cau truc) | 100 | OK 400 | - |
| GET `/etc/passwd` (tuyet doi, khong co `../`) | 100 | OK | - |
| GET `C:/Windows/win.ini` | 100 | OK | - |
| urllib GET etc/passwd x2 duong dan | 100 + 100 | 100% URLError (loi ket noi) | - |
| urllib GET doi chung zzz/qqq | 100 | 400 | - |
Cong sau khi dong: FREE. Ngoai le phia may chu (tong, khong gan duoc theo phep thu): ConnectionResetError/10054 x523, ConnectionAbortedError/10053 x30, **PermissionError/10013 x47 (chua giai thich, khong suy doan)**.
Tong ty le: POST trong pham vi cau hoi 1 den 5b (khong tinh 2d/3a/3b/3z) = 0 loi; GET traversal co `../` + ten tep nhay cam = 100% loi; POST khong token voi than den SAU khi may chu da dong = loi.

## 2. Hai co che KHAC NHAU (khong gop)
### 2.1 POST: may chu tra 403 va dong truoc khi than yeu cau toi -> Windows huy phan hoi da nhan
- Da chung minh (tren may nay): khi than toi sau khi may chu da gui 403 va dong, phan hoi da gui bi Windows loai bo, may khach nhan WinError 10053 o lenh doc (recv) **truoc khi doc duoc dong trang thai** (3a, 3b: 40/40; 3z: 2/200 ngau nhien; 2d: 68/200 voi than lon).
- Khop voi test that bai: `test_thoat_ung_dung` gui xong (tieu de roi than, hai send), nhat ky may chu cua test ghi **da gui 403**, may khach that bai o `getresponse()`/`recv` voi 10053 - dung dau hieu NO_RESPONSE cua 3z. Tan suat 1% cung phu hop viec test "dau PASS, sau FAIL".
- Chua chung minh: ty le that bai cua dung test do tren may nay (1 lan trong 2 lan chay toan bo). Muc nay con "kha nang cao", chua phai da xac nhan.
- Day la hanh vi giao thuc (HTTP/1.0 dong ngay + than toi sau) co the xay ra voi bat ky may khach nao, khong phai loi dac thu cua test; khong lien quan phan mem bao mat (3a/3b la 100% tren ket noi do tool tao, khong co chuoi nhay cam).

### 2.2 GET traversal: ket noi bi huy KHI GUI, truoc khi may chu doc yeu cau
- 100% that bai voi `../` + `etc/passwd` / `etc/hosts`; **0% voi cung cau truc `../` + `zzz/qqq`, `/etc/passwd` tuyet doi, win.ini**. Loi xay ra o `send` (may khach) va may chu ghi ConnectionReset khi con dang doc dong yeu cau. Hai ma loi khac nhau (10053 cho passwd, 10054 cho hosts).
- Ung dung khong co xu ly dac biet cho `etc/passwd` (da kiem tra ma o B7.1: cung cau truc zzz/qqq tra 400). Hanh vi phu thuoc **noi dung chuoi**, ngay tren localhost -> hanh vi kieu bo loc noi dung mang. May co Windows Defender va Symantec Endpoint Protection.
- **Da chung minh**: loi xay ra truoc khi ung dung nhan yeu cau, phu thuoc chuoi, xac dinh 100%. **Chua chung minh**: san pham nao gay ra (can nhat ky cua phan mem do; khong co quyen/khong duoc phep thay doi cau hinh). Khong ket luan Symantec/Defender chi tu ma 10053.
- Phan loai giu: `INCONCLUSIVE - ENVIRONMENT INTERFERENCE` (2 test etc/passwd), nay duoc bang chung doc lap manh hon.

## 2.3 Mau thoi gian tu JSON goc (ms ke tu luc may khach bat dau; 1 mau moi phep thu)
| Phep thu | May chu ghi xong 403 | May chu dong socket | May khach | Ket qua |
|---|---|---|---|---|
| 3a than cham 0,05s | 2,55 | 2,77 | gui than luc ~50; doc loi luc 51,79 | status=None, read=0 byte, 10053 |
| 3b than cham 0,5s | 1,85 | 2,08 | gui than luc ~500; doc loi luc 502,0 | status=None, read=0 byte, 10053 |
| 3z hai lan gui, khong tre | 1,99 | 2,20 (con 2 byte chua doc) | nhan byte dau 1,95 | mau nay OK (loi o 2/200 lan khac) |
| 2d than 1MB | 23,81 | 23,99 (con 130.908 byte chua doc) | nhan du 489 byte luc 23,79 roi 10053 | RESPONSE_THEN_RESET |
| GET etc/passwd | khong ghi phan hoi | 2,94 (may chu chi thay ket noi roi dong) | send that bai luc 2,82, sent=0 byte | 10053 khi gui |
| GET etc/hosts | khong ghi phan hoi | 2,85 | gui duoc 101 byte, doc loi luc 2,60 | 10054 |
| GET zzz/qqq (doi chung) | co | co | doc du 505 byte | 400 |
Y nghia: o 3a/3b may chu da ghi va dong **truoc** khi may khach gui than (2 ms so voi 50/500 ms); phan hoi 403 da roi may chu nhung may khach khong doc duoc byte nao -> phan hoi bi Windows loai khi than toi sau dong. O GET etc/passwd may chu **khong tung nhan duoc yeu cau** (khong co phan hoi nao duoc ghi). Day la bang chung tu tep goc, khong con chi dua vao man hinh.

## 3. Kiem chung H1-H6
| Gia thuyet | Ket luan | Co so |
|---|---|---|
| H1 403 truoc khi doc than -> reset | **Duoc ung ho (bien the)** cho POST: dung khi than toi sau khi may chu dong; than lon (1MB) cung gay. KHONG dung cho "than nho cung tieu de" (2: 200/200 OK) | Muc 2.1 |
| H2 keep-alive | Khong ung ho | HTTP/1.0, dong sau moi phan hoi, khong co header Connection |
| H3 may khach dong socket con du lieu chua doc | Khong ung ho cho cac phep thu nay | May khach doc het/ cho EOF |
| H4 shutdown dong may chu som | Loai tru cho test (Event khong dung may chu) | Doc ma test_ui.py + server.py |
| H5 phan mem bao mat | **Dung cho GET traversal (manh, chua dinh danh san pham)**; khong dung cho POST 403 | Muc 2.2 |
| H6 khac biet Windows/Linux | **Co**: Linux giao phan hoi du ke ca khi RST; Windows loai bo | 10.940 phep Linux 0 loi vs Windows 40/40 (3a/3b) |

## 4. Phuong an sua (DE XUAT; CHUA triien khai; can Technical Lead duyet)
Pham vi: chi nhanh tu choi POST (403 BAD_HOST, 403 BAD_TOKEN, 413) trong lnm_ui/server.py. Khong dung den GET traversal (moi truong).
| Phuong an | Mo ta | Uu | Rui ro/gioi han |
|---|---|---|---|
| **A (khuyen nghi): tu choi roi "lingering close" co gioi han** | Gui 403 kem `Connection: close`; shutdown(SHUT_WR); roi doc-vut toi da **min(Content-Length, 64KB)** byte trong tong thoi han **~1-2 s** (socket timeout); sau do dong | Khong con byte toi sau khi dong -> khong RST -> phan hoi toi noi; tuong tu nginx/Apache | Slow-client: moi ket noi giu thread toi da ~2 s (chi localhost, thread daemon, khong chan shutdown); than > 64KB hoac Content-Length khong hop le: khong doc vo han (dong), co the van mat phan hoi trong truong hop cuc doan (da chap nhan: 2d van doc duoc phan hoi 132/200) |
| B: chi them `Connection: close` va dong co kiem soat, khong doc than | Doi 403 |  Don gian nhat | Khong giai quyet 3a/3b (than toi sau): khong du |
| C: doc than day du truoc moi quyet dinh | Doc `Content-Length` byte roi moi kiem tra token | Phan hoi sau khi doc | **Khong chap nhan**: doc than truoc khi xac thuc, mo cua DoS, vi pham yeu cau "khong doc vo han" |
| D: khong sua; chi chay lai test/ghi nhan | - | Khong doi ma | Giu nguyen test FAIL ngau nhien tren Windows |
An toan cho A: Content-Length trung lap/am/khong phai so -> khong doc, dong ngay (chong request smuggling); Transfer-Encoding: khong ho tro -> khong doc, dong; han muc thoi gian TONG (khong chi moi lan doc); khong anh huong /api/shutdown hop le (nhanh co token khong doi); shutdown cua may chu dung daemon thread nen khong bi chan.
Test hoi quy de xuat (them, khong sua test cu): (1) 403 van tra dung cho khong token/Host la (cac test hien co); (2) than toi cham 0,3 s sau khi may chu da phan hoi -> may chu van doc than truoc khi dong (do bang S2.shutdown_request: unread=0); (3) Content-Length 1MB khong token -> may chu khong doc qua 64KB va dong trong <= 3 s; (4) may khach khong gui than nhung khai bao CL -> may chu dong trong <= 3 s, khong treo; (5) Content-Length hai gia tri / am -> dong ngay; (6) POST co token + shutdown van 200 va dung may chu; (7) tools/b7_2_repro.py tren Windows: 3a/3b/3z/2d phai OK (so voi 40/40 loi hien tai).
Rollback: khoi phuc lnm_ui/server.py tu LNM_B7_1_portable.zip (sha ead1f527...); khong dong ZIP.

## 5. Dieu kien xin duyet sua (tieu chi E)
| # | Dieu kien | Dat? |
|---|---|---|
| 1 | Test tai hien on dinh | **Co**: 3a/3b 100% tren Windows (40/40); 3z 1%; test that gian doan |
| 2 | Xac dinh nguyen nhan | **Co (co che POST)**; GET traversal = moi truong (khong sua) |
| 3 | Test hoi quy bao ve 403 | Co san + de xuat muc 4 |
| 4 | Kiem tra than va timeout | De xuat; chua trien khai |
| 5 | Anh huong shutdown | Da danh gia: khong doi nhanh co token; daemon thread |
| 6 | Rollback | Co |
=> **Du co so XIN DUYET** mot thay doi hep (B7.3) o nhanh tu choi POST theo phuong an A. Chua duoc phep trien khai cho den khi Technical Lead duyet.

## 6. Cho de xuat buoc tiep
1. Quyet dinh cua Technical Lead ve B7.3 (phuong an A, pham vi hep, test hoi quy 1-7, chay lai tools/b7_2_repro.py + pytest tren Windows).
2. (Da xong) Tep JSON goc da nhan va luu.
3. Tuy chon: do ty le that bai cua dung test (vd. chay test_ui.py::TestShutdown nhieu lan) - chi khi can bang chung bo sung.

## 7. Trang thai
W03: FAIL (3 failed: 2 `etc/passwd` = INCONCLUSIVE - ENVIRONMENT INTERFERENCE ve ban chat, test shutdown = diem yeu ung dung o nhanh tu choi POST tren Windows). W13 NOT TESTED. W11 PASS WITH LIMITATION. B7 PARTIAL. Chua nang hang.
