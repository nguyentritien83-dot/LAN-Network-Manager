# B7.3 - Sua nhanh TU CHOI POST (phuong an A da duoc Technical Lead duyet)

Trang thai: da trien khai va kiem thu tren Linux (Python 3.9/3.11/3.12/3.13). **Windows: NOT TESTED** (chua co ket qua that sau khi sua). B7 van PARTIAL; khong tu nang hang.

## 1. Van de (bang chung B7.2, Windows that)
May chu tra 403 roi dong ngay; than yeu cau toi sau -> Windows loai bo phan hoi da nhan, may khach nhan WinError 10053 (3a/3b: 40/40, 3z: 2/200, 2d: 68/200). Bang chung: b7_2_evidence/windows_20261215_071837/, B7_2_WINDOWS_REPRO_REPORT.md.
Khong thuoc pham vi sua: GET `../` + etc/passwd|hosts bi cat ket noi truoc khi toi ung dung (can thiep moi truong) - van la INCONCLUSIVE - ENVIRONMENT INTERFERENCE.

## 2. Thay doi (chi lnm_ui/server.py)
- Hang so moi: DRAIN_MAX = MAX_BODY (64KB), DRAIN_TIMEOUT = 2,0 s (han muc TONG), BODY_TIMEOUT = 10,0 s (han muc TONG).
- `_content_length()`: chap nhan dung MOT Content-Length la so thap phan <= 12 chu so; Transfer-Encoding, Content-Length lap/am/khong phai so -> khong doc than (chong request smuggling).
- `_reject()`: gui phan hoi kem `Connection: close`, shutdown chieu ghi, roi `_drain_body()`; dung cho 403 BAD_HOST, 403 BAD_TOKEN, 413 TOO_LARGE, 408 TIMEOUT (408 khong doc bo).
- `_drain_body()`: doc bo toi da min(Content-Length, DRAIN_MAX) byte trong tong DRAIN_TIMEOUT; khong nem ngoai le; khong bao gio doc vo han.
- `_read_body()`: POST hop le nhan than trong tong BODY_TIMEOUT; qua han -> 408 va dong; ket noi dong som -> bo yeu cau.
- Khong doi: GET, cac tuyen /api/*, xac thuc token/Host, MAX_BODY, ma thoat, luong shutdown hop le. Dong 413 cho Content-Length khong hop le (truoc day cung 413) nay di qua _reject; Content-Length LAP truoc day lay gia tri dau, nay bi tu choi 413 (cung co chu y bao mat).
- 90 dong diff; chi 7 dong cu bi thay (cac dong tu choi/doc than trong do_POST). Toan bo lnm/**, app_core.py, views.py, __main__.py giong het goi B7.1.
- Khong dung them thu vien; khong them `socket` moi (test bao ve cu van dung nguyen, khong sua test cu).

## 3. Sao luu / Rollback
- Sao luu: lnm_ui/server.py.bak_b7_3 (sha256 200ec5f8a6851001...), CHANGELOG.md.bak_b7_3, tools/b7_2_repro.py.bak_b7_3.
- Rollback: chep lnm_ui/server.py.bak_b7_3 de len lnm_ui/server.py (hoac lay lnm_ui/server.py tu LNM_B7_1_portable.zip); xoa tests/test_b7_3_post_reject.py (test se that bai neu rollback - dung ky vong). Goi B7 (6db83843...) va B7.1 (ead1f527...) khong bi sua.
- Bang chung B7.2 giu nguyen (b7_2_evidence/, B7_2_*_REPORT.md).

## 4. Kiem thu (Linux) - tests/test_b7_3_post_reject.py, 19 test
Truoc khi sua (server.py.bak_b7_3): **6 FAIL** (dong truoc khi than toi; con byte chua doc; khong co Connection: close; doc vuot gioi han; 413 khong close; 408 khong co). Sau khi sua: **19 PASS** (lap 3 lan on dinh).
| Ca kiem thu bat buoc | Ket qua |
|---|---|
| POST body gui binh thuong (co token, shutdown + JSON hop le, 2 lan gui) | PASS |
| POST khong token, body gui hai lan khong tre (30 lan) - khong con byte chua doc | PASS |
| POST khong token, body toi cham 0,4 s - may chu cho va doc than truoc khi dong | PASS (truoc sua: FAIL) |
| POST vuot gioi han kich thuoc (khong token, 300KB; co token > MAX_BODY: 413 + close) | PASS (chi doc <= DRAIN_MAX) |
| POST vuot gioi han thoi gian: khai bao than khong gui (DRAIN_TIMEOUT); than nho giot (slowloris, han muc tong); POST hop le khong gui than -> 408 | PASS |
| Content-Length lap / am / khong phai so / Transfer-Encoding -> khong doc than, dong ngay | PASS (4) |
| GET etc/passwd, GET etc/hosts, GET zzz/qqq doi chung, GET /api/state | PASS (tren Linux: 400/404/200 nhu cu; khong ro ri noi dung) |
| Giai phong tai nguyen: 40 ket noi cham tu choi -> so thread tro ve nen; cong FREE sau khi dong | PASS |
| Hoi quy toan bo | py3.9: 1015 passed, 14 skipped; py3.11: 1015/14; py3.12: 1015/14; py3.13: 1020 passed, 9 skipped; **0 failed** |
Doi chieu B7.2: tools/b7_2_repro.py tren Linux sau khi sua (n=200): moi POST OK 100%, phan hoi co `Connection: close`, byte chua doc luc dong = 0 (tru 2d 1MB: bi gioi han DRAIN_MAX, phan hoi van den), GET passwd/hosts tra 400 (khong co bo loc), cong FREE, khong ngoai le may chu. Tep: b7_2_evidence/repro_linux_after_b7_3.json.
**Windows: NOT TESTED**: can chay lai tools/b7_2_repro.py (3a/3b/3z/2d) va pytest tren Windows de xac nhan; ky vong: 3a/3b/3z = OK; GET etc/passwd|hosts van loi (moi truong).

## 5. Gioi han con ton tai
- Than > DRAIN_MAX (64KB) khong duoc doc het: may khach cuc doan co the van mat phan hoi tren Windows (2d: 33% truoc khi sua; chua do lai tren Windows).
- Moi ket noi bi tu choi co the giu 1 thread toi da ~2 s (chi localhost, thread daemon).
- Cac that bai GET `../`+etc/passwd|hosts do moi truong (Defender/Symantec chua duoc dinh danh) khong duoc sua; hai test do van co the that bai tren may co phan mem do (phan loai INCONCLUSIVE - ENVIRONMENT INTERFERENCE).
- PermissionError/10013 phia may chu (47 lan, B7.2) chua giai thich.
- B4 snapshot_id 1 giay, symlink va cac rui ro cu nhu ghi o B7: khong doi.

---
# Phu luc - Ket qua Windows that dau tien cua B7.3 (run_20261215_103500)
Moi truong: Windows 11 Pro 10.0.26200; Python 3.14.10; khong Admin; goi LNM_B7_3_portable.zip sha dc884050db825038... (khop). Bang chung: b7_3_evidence/windows_20261215_103500/. Tong ket tu dong: PASS=31, FAIL=1, INCONCLUSIVE=0, NOT TESTED=1 (W13).
| Muc | Ket qua |
|---|---|
| W00-W02, W04-W12 (E2E 20/20, cong ban, dong ung dung, sao luu/phuc hoi, W11, W12) | PASS (W11: PASS WITH LIMITATION nhu cu) |
| W13 checklist 10 man hinh | NOT TESTED |
| **W03 pytest** | **4 failed, 1015 passed, 11 skipped** (tu dong: FAIL) |
Phan tich W03 (doc tu pytest_py3.14.txt):
- **test_ui.py::TestShutdown::test_thoat_ung_dung: PASS** (that bai o B7.1). Ca 2 test B7.3 moi lien quan POST (than cham, hai lan gui...) PASS tren Windows. Luu y: day moi la 1 lan chay; loi cu chi ~1% moi lan nen CHUA du de ket luan da het - can chay tools/b7_2_repro.py (3a/3b/3z/2d) tren ban B7.3.
- 4 that bai deu la `ConnectionAbortedError WinError 10053` voi duong dan chua `../` + `etc/passwd`|`etc/hosts`: 2 test cu (da phan loai o B7.1) + **2 test MOI cua B7.3** (test_GET_khong_doi_hanh_vi[...etc/passwd], [...etc/hosts]) - do Technical Lead yeu cau kiem tra GET etc/passwd, etc/hosts; chung chua dung chuoi bi can thiep moi truong. Mau loi giong het B7.2 (bi huy khi gui, may chu khong nhan duoc yeu cau). Test GET doi chung zzz/qqq va /api/state PASS.
- Cong cu phan loai tu dong chi biet 2 id cu nen xep FAIL cho 2 test moi (dung theo quy tac: khong tu nang). Phan tich thu cong: ca 4 = `INCONCLUSIVE - ENVIRONMENT INTERFERENCE` (cung co che, cung bang chung B7.2); **de nghi Technical Lead chap nhan** mo rong danh sach KNOWN_ENV cho 2 id moi (cai tien cong cu, chua lam, khong sua goi da phat hanh dc884050...). Day la loi thiet ke test cua toi khi dua chuoi nhay cam vao test chay tren Windows; khong sua test de ne bo loc.
- Tren Windows khong con that bai nao phat sinh tu ung dung.
Viec con lai de dong B7.3 tren Windows: chay tools/b7_2_repro.py cua ban B7.3 (huong dan trong tin nhan), W13, va (tuy chon) lap lai test_thoat_ung_dung de do ty le.

---
# Phu luc 2 - Phep do B7.2 chay tren ban B7.3, Windows that (run 20261215_105131)
Script tools/b7_2_repro.py (B7.3) sha 000debe0bb23fd5c8a321d36a11fa5a7dee3e2e0411b2176c9d246252ed3f40a, `--n 200`, Windows 11 10.0.26200, Python 3.14.10, goc ung dung la ban B7.3 (LNM_B7_3_Pilot). Bang chung: b7_3_evidence/windows_b7_2_repro_on_b7_3_console_paste_20261215_1051.txt (tep JSON goc nam tren may nguoi dung, chua gui; man hinh da du cac con so).
| Tinh huong | B7.1 (truoc sua, B7.2) | B7.3 (sau sua) |
|---|---|---|
| 3a than cham 0,05s | NO_RESPONSE 20/20 | **OK 20/20** |
| 3b than cham 0,5s | NO_RESPONSE 20/20 | **OK 20/20** |
| 3z hai lan gui (cach urllib) | NO_RESPONSE 2/200 | **OK 200/200** |
| 2d than 1MB | 68/200 loi (67 sau-phan-hoi + 1 mat phan hoi) | 2/200 RESPONSE_THEN_RESET (may khach doc DU phan hoi roi moi bi reset); **khong con NO_RESPONSE** |
| 1, 1b, 2, 2b, 2c, 4, 5, 5b | OK | OK 100%; phan hoi tu choi co `Connection: close` |
| 2 POST urllib lien tiep (nhu test) | 0 loi/200 | 0 loi/200 |
| GET etc/passwd (3 dang), etc/hosts | NO_RESPONSE 100% (moi truong) | NO_RESPONSE 100% (khong doi - ngoai pham vi) |
| GET zzz/qqq, /etc/passwd tuyet doi, win.ini, /api/state | OK | OK |
Cong sau khi dong: FREE.
Ngoai le phia may chu: tong 600 (530 x 10054, 36 x 10053, 34 x 10013) - truoc sua cung tong 600 (523/30/47). 600 = 4 duong dan GET raw x 100 (G1, G2, G3, G5) + 2 duong dan urllib x 100: **toan bo so ngoai le tuong ung dung voi cac phep thu GET traversal bi moi truong cat**; khong con phan du de gan cho POST. (Suy luan bang so hoc, khong co dinh danh tung ngoai le; PermissionError/10013 co the do cung can thiep moi truong - chua chung minh.)
**Ket luan:** loi co che POST (mat phan hoi 403 khi than toi sau khi may chu dong) **da het trong phep do co kiem soat tren Windows** (mot lan chay, n=200). Gioi han con lai duoc ghi: than > 64KB (2/200 reset SAU khi da doc du phan hoi). GET traversal etc/passwd|hosts: van do moi truong, khong doi. Chua tu tuyen bo chap nhan; cho Technical Lead xem xet.

> Xem them: B7_3_TECHNICAL_REVIEW.md (phan loai W03 chot, hash day du, trang thai nghiem thu). Phu luc 2 o tren duoc dinh chinh boi muc 2-3 cua review: 2/200 o body 1MB la reset SAU KHI may khach da doc du phan hoi.
