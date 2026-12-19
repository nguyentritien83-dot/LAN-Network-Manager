"""B7.5 - chinh sach phan loai W03: DUNG bon test GET traversal bi nhieu moi truong (chu ky rieng tung test); moi truong hop khac -> FAIL.
Du lieu: trich doan THAT tu pytest tren Windows (Python 3.14.10) cua pilot B7.3 (4 failed, 1015 passed, 11 skipped)."""
import importlib.util
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(__file__))
from test_b7_pilot import PY  # noqa: E402

spec = importlib.util.spec_from_file_location("b7_classify_pytest", os.path.join(ROOT, "tools", "b7_classify_pytest.py"))
CL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CL)

EXC5 = os.path.join(os.path.dirname(__file__), "data_b7_5", "pytest_win314_b7_3_excerpt.txt")
EXC1 = os.path.join(os.path.dirname(__file__), "data_b7_1", "pytest_win314_excerpt.txt")
FULL = os.path.join(ROOT, "b7_3_evidence", "windows_20261215_103500", "pytest_py3.14.txt")

FOUR = [
    "tests/test_b6_security_review.py::test_tai_ve_qua_http_khong_thoat[export-x/../../../etc/passwd]",
    "tests/test_b7_3_post_reject.py::test_GET_khong_doi_hanh_vi[/api/download?path=export-x/../../../etc/passwd-ok1]",
    "tests/test_b7_3_post_reject.py::test_GET_khong_doi_hanh_vi[/api/download?path=../../etc/hosts-ok2]",
    "tests/test_ui.py::TestSecurity::test_tai_ve_chong_duyet_thu_muc[../../etc/passwd]",
]
OK1_HDR = "test_GET_khong_doi_hanh_vi[/api/download?path=export-x/../../../etc/passwd-ok1]"
OK2_HDR = "test_GET_khong_doi_hanh_vi[/api/download?path=../../etc/hosts-ok2]"


def _txt():
    return open(EXC5, encoding="utf-8").read()


def _section(text, title_part):
    """Tra ve (bat dau, ket thuc) cua khoi loi co tieu de chua title_part."""
    lines = text.split("\n")
    idx = [i for i, l in enumerate(lines) if re.match(r"^_+ (.+?) _+$", l) and re.search(r"[A-Za-z0-9]", l)]
    a = next(i for i in idx if title_part in lines[i])
    b = next((i for i in idx if i > a), len(lines))
    return lines, a, b


def _edit_section(text, title_part, fn):
    lines, a, b = _section(text, title_part)
    body = "\n".join(lines[a:b])
    return "\n".join(lines[:a] + [fn(body)] + lines[b:])


# ------------------------------------------------------------------ chinh sach chi gom DUNG bon test
def test_KNOWN_ENV_la_dung_bon_id_chinh_xac_va_co_chu_ky_cho_tung_id():
    assert sorted(CL.KNOWN_ENV) == sorted(FOUR) and len(CL.KNOWN_ENV) == 4 == len(set(CL.KNOWN_ENV))
    assert set(CL.ENV_SIGNATURES) == set(FOUR)
    assert all(not tid.endswith("*") and "*" not in tid for tid in CL.KNOWN_ENV)       # khong khop mau


def test_bon_id_ton_tai_that_trong_bo_test_khong_bi_troi_id():
    r = subprocess.run([PY, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"] + FOUR, cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-500:] + r.stderr[-300:]
    listed = [l.strip() for l in r.stdout.splitlines() if "::" in l]
    assert sorted(listed) == sorted(FOUR), listed


# ------------------------------------------------------------------ ket qua that tren Windows: raw khong doi, classified la INCONCLUSIVE_ENV
def test_ket_qua_windows_that_raw_4_failed_1015_passed_11_skipped_va_phan_loai_INCONCLUSIVE_ENV():
    r = CL.classify(_txt())
    assert r["raw"] == {"passed": 1015, "failed": 4, "skipped": 11, "summary_line": "4 failed, 1015 passed, 11 skipped in 105.04s"}
    c = r["classified"]
    assert c["verdict"] == "INCONCLUSIVE_ENV" and sorted(c["env_interference"]) == sorted(FOUR) and c["real_failures"] == []
    assert c["policy"] == "B7.5-W03-GET-traversal-4-tests"
    # cac khoa cu (tuong thich nguoc) khop khoa moi, so lieu goc khong bi dieu chinh theo phan loai
    assert (r["passed"], r["failed"], r["skipped"], r["verdict"]) == (1015, 4, 11, "INCONCLUSIVE_ENV")


@pytest.mark.skipif(not os.path.isfile(FULL), reason="khong co b7_3_evidence (vd. dang chay tu goi giai nen)")
def test_toan_bo_log_pytest_windows_goc_cung_ra_dung_bon_test():
    r = CL.classify(open(FULL, encoding="utf-8-sig", errors="replace").read())
    assert r["raw"]["failed"] == 4 and r["raw"]["passed"] == 1015 and r["raw"]["skipped"] == 11
    assert r["classified"]["verdict"] == "INCONCLUSIVE_ENV" and sorted(r["classified"]["env_interference"]) == sorted(FOUR)
    assert r["classified"]["real_failures"] == []


def test_ket_qua_B7_1_cu_hai_test_van_phan_loai_nhu_truoc():
    r = CL.classify(open(EXC1, encoding="utf-8").read())
    assert r["verdict"] == "INCONCLUSIVE_ENV" and len(r["env_interference"]) == 2 and r["raw"]["failed"] == 2


# ------------------------------------------------------------------ KHONG mo rong: moi truong hop khac phai la FAIL
def test_loi_10053_o_test_khac_van_la_FAIL_va_bon_test_kia_van_la_ENV():
    t = _txt().replace("4 failed, 1015 passed, 11 skipped", "5 failed, 1014 passed, 11 skipped")
    other = "tests/test_ui.py::TestSecurity::test_tai_ve_chong_duyet_thu_muc[/etc/passwd]"
    t = t.replace("4 failed", "5 failed").replace("\nFAILED tests/test_ui.py", "\nFAILED " + other + "\nFAILED tests/test_ui.py")
    t += "\n_______ TestSecurity.test_tai_ve_chong_duyet_thu_muc[/etc/passwd] ________\nE ConnectionAbortedError: [WinError 10053]\n"
    # dat khoi loi moi TRUOC dong tong ket de pytest-like; classifier chi can khoi + dong FAILED
    r = CL.classify(t)
    assert r["classified"]["verdict"] == "FAIL" and r["classified"]["real_failures"] == [other]
    assert sorted(r["classified"]["env_interference"]) == sorted(FOUR)


@pytest.mark.parametrize("bad", [
    "tests/test_b7_3_post_reject.py::test_GET_khong_doi_hanh_vi[/api/download?path=export-x/../../../zzz/qqq-ok3]",   # test anh em cung ham
    "tests/test_b7_3_post_reject.py::test_GET_khong_doi_hanh_vi[/api/state-ok0]",
    "tests/test_other.py::test_GET_khong_doi_hanh_vi[/api/download?path=../../etc/hosts-ok2]",                          # cung ten ham, khac tep
    "tests/test_b7_3_post_reject.py::test_GET_khong_doi_hanh_vi[/api/download?path=../../etc/hosts-ok2x]",             # id dai hon
    "tests/test_ui.py::TestSecurity::test_tai_ve_chong_duyet_thu_muc[../../etc/passwd2]",
])
def test_id_gan_giong_khong_duoc_coi_la_ENV(bad):
    short = bad.split("::", 1)[1].replace("TestSecurity::", "TestSecurity.")
    t = ("=================================== FAILURES ===================================\n"
         "_______ %s ________\nE       ConnectionAbortedError: [WinError 10053] x\n"
         "=========================== short test summary info ============================\nFAILED %s\n"
         "1 failed, 10 passed in 1.00s\n") % (short, bad)
    r = CL.classify(t)
    assert r["verdict"] == "FAIL" and r["classified"]["env_interference"] == [] and r["classified"]["real_failures"] == [bad]


def test_cung_id_nhung_loi_khong_phai_chu_ky_la_FAIL():
    # (a) test ok1/b6/ui: bo moi dau hieu ngat ket noi khoi khoi loi cua CHINH test do
    for title, tid in ((OK1_HDR, FOUR[1]), ("test_tai_ve_qua_http_khong_thoat[export-x/../../../etc/passwd]", FOUR[0]), ("TestSecurity.test_tai_ve_chong_duyet_thu_muc[../../etc/passwd]", FOUR[3])):
        def strip(b):
            for mk in CL.CONN_MARKERS + ("10053", "10054"):
                b = b.replace(mk, "x")
            return b
        r = CL.classify(_edit_section(_txt(), title, strip))
        assert r["verdict"] == "FAIL" and r["classified"]["real_failures"] == [tid], (title, r["classified"])
        assert len(r["classified"]["env_interference"]) == 3
    # (b) ok2: phan hoi rong KHONG con la chu ky khi lan nay ma trang thai khac / co noi dung
    r = CL.classify(_edit_section(_txt(), OK2_HDR, lambda b: b.replace("assert (None in (400, 404))", "assert (500 in (400, 404))").replace("_status(b'')", "_status(b'HTTP/1.0 500')")))
    assert r["verdict"] == "FAIL" and r["classified"]["real_failures"] == [FOUR[2]]
    # (c) ok2: loi khac han (assert sai khac) -> FAIL
    r = CL.classify(_edit_section(_txt(), OK2_HDR, lambda b: b.replace("AssertionError: assert (None in (400, 404))", "AssertionError: assert False")))
    assert r["verdict"] == "FAIL" and r["classified"]["real_failures"] == [FOUR[2]]


def test_chu_ky_o_khoi_khac_khong_lay_sang_khoi_cua_test_dang_xet():
    # xoa chu ky khoi ok1, nhung cac khoi lien ke con nguyen chu 10053 -> ok1 van phai FAIL (khoi duoc tach chinh xac)
    def strip(b):
        return b.replace("ConnectionAbortedError", "Err").replace("WinError 10053", "Err")
    r = CL.classify(_edit_section(_txt(), OK1_HDR, strip))
    assert r["classified"]["real_failures"] == [FOUR[1]] and r["verdict"] == "FAIL"


def test_khong_co_dong_FAILED_thi_khong_phan_loai_gi_ca_va_so_dem_goc_khong_doi():
    t = "=== FAILURES ===\n_______ test_x[a] ________\nE ConnectionAbortedError\n4 failed, 1015 passed, 11 skipped in 1.00s\n"
    r = CL.classify(t)
    assert r["raw"]["failed"] == 4 and r["verdict"] == "FAIL" and r["classified"]["env_interference"] == []      # so dem != dong FAILED -> FAIL, khong nuot
    assert CL.classify("1020 passed, 9 skipped in 90.00s")["verdict"] == "PASS"
    assert CL.classify("rac")["verdict"] == "UNKNOWN" and CL.classify("rac")["raw"]["failed"] is None


def test_chi_mot_trong_bon_that_bai_cung_la_ENV_khong_phu_thuoc_so_luong():
    t = _txt()
    only = [FOUR[1]]
    t1 = re.sub(r"^FAILED (?!%s).*$\n" % re.escape(FOUR[1]), "", t, flags=re.M).replace("4 failed, 1015 passed", "1 failed, 1018 passed")
    r = CL.classify(t1)
    assert r["classified"]["env_interference"] == only and r["verdict"] == "INCONCLUSIVE_ENV" and r["raw"]["failed"] == 1


def test_tach_khoi_chap_nhan_tieu_de_rut_gon_va_bo_dong_ngan_cach():
    s = CL._split_sections("_ _ _ _ _ _ _ _\n_ ten[a-ok1] _\nthan1\n_ _ _ _ _ _ _\nthan2\n____ ten2 ____\nB\n")
    assert list(s) == ["ten[a-ok1]", "ten2"] and "than2" in s["ten[a-ok1]"] and s["ten2"].strip() == "B"


def test_CLI_ma_thoat_3_va_co_khoa_raw_va_classified():
    r = subprocess.run([PY, os.path.join(ROOT, "tools", "b7_classify_pytest.py"), EXC5], capture_output=True, text=True)
    d = json.loads(r.stdout)
    assert r.returncode == 3 and d["raw"]["failed"] == 4 and d["classified"]["verdict"] == "INCONCLUSIVE_ENV"
    r2 = subprocess.run([PY, os.path.join(ROOT, "tools", "b7_classify_pytest.py"), "khong_co_tep.txt"], capture_output=True, text=True)
    assert r2.returncode == 2 and json.loads(r2.stdout)["verdict"] == "UNKNOWN"


def test_cong_cu_khong_sua_ung_dung_hay_test_goc():
    """Chinh sach nam o cong cu phan loai, khong nam trong ma ung dung."""
    src = open(os.path.join(ROOT, "lnm_ui", "server.py"), encoding="utf-8").read()
    assert "KNOWN_ENV" not in src and "b7_classify" not in src
