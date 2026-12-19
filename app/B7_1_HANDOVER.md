# B7.1 - Ban giao (chi cong cu kiem thu; KHONG doi ung dung)

Trang thai: B7 van PARTIAL. B7.1 chi sua cong cu; ket luan chi xet lai sau khi co ket qua Windows that.

## Thay doi
Moi: tools/b7_port_check.py, tools/b7_classify_pytest.py, tests/test_b7_1_tools.py (12 test), tests/data_b7_1/pytest_win314_excerpt.txt, B7_1_UI_CHECKLIST.md, B7_1_HANDOVER.md.
Sua: tools/b7_e2e_smoke.py (--shutdown-only, chong chet), tools/run_b7_windows_tests.ps1 (W03/W07/W08/W09/W10/W11/W12/W13), tools/build_portable_zip.py, CHANGELOG.md, B7_RUNBOOK.md.
Khong doi: lnm/**, lnm_ui/**, B1-B6, ipc_v2, dist/LNM_B7_portable.zip.

## Ket luan tung muc (quy tac)
- W03: 2 test etc/passwd bi cat ket noi -> INCONCLUSIVE - ENVIRONMENT INTERFERENCE (khong tinh PASS, khong tinh loi ung dung); that bai khac = FAIL.
- W08: PASS chi khi ma thoat = 0, cong bind that FREE, khong con tien trinh. W10: chi chay khi cong FREE.
- W11: PASS WITH LIMITATION cho den khi co bang chung nhom tai khoan. W12: tu dong, PATH tam thoi trong tien trinh con.
- PowerShell sau khi sua: CHUA chay tren Windows (NOT TESTED) - chi kiem tra tinh + test Python tren Linux.

## Chay MOT lan
Dat LNM_B7_1_portable.zip va START_B7_1_WINDOWS_PILOT.ps1/.cmd cung thu muc (vd. Downloads); nhap dup .cmd (khong can Administrator, khong cai/go Python, khong doi PATH). Khi cua so hien "Press any key" thi moi nen nen thu muc results_b7 gui lai. Sau do dien B7_1_UI_CHECKLIST.md.
