"""B7.1 - test hoi quy cho cong cu kiem thu Windows Pilot (chay duoc tren Linux va Windows)."""
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_b7_pilot import PY, ROOT, free_port, start, stop, wait_up  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


PC = _load("b7_port_check", "tools/b7_port_check.py")
CL = _load("b7_classify_pytest", "tools/b7_classify_pytest.py")
EXCERPT = os.path.join(os.path.dirname(__file__), "data_b7_1", "pytest_win314_excerpt.txt")
SMOKE = os.path.join(ROOT, "tools", "b7_e2e_smoke.py")
PS1 = os.path.join(ROOT, "tools", "run_b7_windows_tests.ps1")


# ---------------- W08: --shutdown-only (truoc B7.1: tham so khong ton tai; chay --shutdown lam crash o E04 khi du lieu da co)
def test_shutdown_only_dong_ung_dung_ma_thoat_0_va_giai_phong_cong(tmp_path):
    port = free_port()
    p = start(str(tmp_path / "d"), port)
    try:
        assert wait_up(port, p)
        out = tmp_path / "sd.json"
        r = subprocess.run([PY, SMOKE, "--url", "http://127.0.0.1:%d" % port, "--shutdown-only", "--out", str(out)], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        res = json.load(open(out, encoding="utf-8"))
        assert len(res) == 1 and res[0]["status"] == "PASS"
        assert p.wait(20) == 0
        assert PC.check(port)["state"] == "FREE"
    finally:
        stop(p)


def test_chay_e2e_lan_hai_tren_du_lieu_da_co_khong_chet_va_van_ghi_ket_qua(tmp_path):
    port = free_port()
    p = start(str(tmp_path / "d"), port)
    try:
        assert wait_up(port, p)
        for i in range(2):
            out = tmp_path / ("o%d.json" % i)
            r = subprocess.run([PY, SMOKE, "--url", "http://127.0.0.1:%d" % port, "--out", str(out)], capture_output=True, text=True, timeout=300)
            assert "Traceback" not in r.stderr, r.stderr[-400:]      # truoc B7.1: chet bang KeyError, khong ghi ket qua
            res = json.load(open(out, encoding="utf-8"))
            assert res and all(x["status"] in ("PASS", "FAIL") for x in res)
            if i == 0:
                assert len(res) >= 19 and all(x["status"] == "PASS" for x in res)   # du lieu sach: dat het (E20 chi khi co --data-dir)
            else:
                # E2E duoc thiet ke chay tren thu muc du lieu SACH; lan hai khong duoc chet, phai ghi ro loi cong cu (khong PASS gia)
                assert any(x["test"].startswith("E99") and x["status"] == "FAIL" for x in res) or all(x["status"] == "PASS" for x in res)
    finally:
        stop(p)


# ---------------- W10: kiem tra cong bang bind that
def test_port_check_FREE_IN_USE_ERROR():
    assert PC.check(free_port())["state"] == "FREE"
    held = socket.socket()
    held.bind(("127.0.0.1", 0))
    held.listen(1)
    try:
        port = held.getsockname()[1]
        assert PC.check(port)["state"] == "IN_USE"
        r = subprocess.run([PY, os.path.join(ROOT, "tools", "b7_port_check.py"), "--port", str(port)], capture_output=True, text=True)
        assert r.returncode == 1 and json.loads(r.stdout)["state"] == "IN_USE"
    finally:
        held.close()
    assert PC.check(0)["state"] == "ERROR" and PC.check(70000)["state"] == "ERROR"


def test_port_check_cong_dang_do_ung_dung_la_IN_USE_roi_FREE_sau_khi_thoat(tmp_path):
    port = free_port()
    p = start(str(tmp_path / "d"), port)
    try:
        assert wait_up(port, p)
        assert PC.check(port)["state"] == "IN_USE"            # bind that, khong dua vao thong bao cu
    finally:
        stop(p)
    assert PC.check(port)["state"] == "FREE"


# ---------------- W03: phan loai (dung ket qua Windows that)
def test_phan_loai_ket_qua_windows_that_la_ENV_INTERFERENCE():
    r = CL.classify(open(EXCERPT, encoding="utf-8").read())
    assert r["verdict"] == "INCONCLUSIVE_ENV", r
    assert r["real_failures"] == [] and len(r["env_interference"]) == 2
    assert r["failed"] == 2 and r["passed"] == 986 and r["skipped"] == 8


def test_that_bai_khac_hoac_loi_khac_van_la_FAIL():
    base = open(EXCERPT, encoding="utf-8").read()
    # 1) them mot that bai that
    t1 = base.replace("2 failed, 986 passed", "3 failed, 985 passed").replace(
        "FAILED tests/test_ui.py::TestSecurity::test_tai_ve_chong_duyet_thu_muc[../../etc/passwd]",
        "FAILED tests/test_ui.py::TestSecurity::test_tai_ve_chong_duyet_thu_muc[../../etc/passwd]\nFAILED tests/test_core.py::test_khac - assert 1 == 2")
    assert CL.classify(t1)["verdict"] == "FAIL"
    # 2) cung ten test nhung loi KHONG phai ngat ket noi -> khong duoc coi la nhieu moi truong
    t2 = base.replace("ConnectionAbortedError", "AssertionError").replace("WinError 10053", "x").replace("ConnectionResetError", "y").replace("WinError 10054", "z")
    r2 = CL.classify(t2)
    assert r2["verdict"] == "FAIL" and r2["env_interference"] == []
    # 3) khong co that bai -> PASS
    assert CL.classify("986 passed, 8 skipped in 91.27s (0:01:31)")["verdict"] == "PASS"
    # 4) khong doc duoc -> UNKNOWN
    assert CL.classify("rac")["verdict"] == "UNKNOWN"


def test_classifier_cli_ma_thoat():
    r = subprocess.run([PY, os.path.join(ROOT, "tools", "b7_classify_pytest.py"), EXCERPT], capture_output=True, text=True)
    assert r.returncode == 3 and json.loads(r.stdout)["verdict"] == "INCONCLUSIVE_ENV"


# ---------------- Kiem tra tinh script PowerShell (khong chay duoc PowerShell o day -> chi chung minh cau truc, KHONG phai bang chung Windows)
def _ps1():
    return open(PS1, encoding="utf-8-sig").read()


def test_ps1_giu_handle_doc_ExitCode_va_khong_dung_ExitCode_truc_tiep():
    t = _ps1()
    assert "$null = $pr.Handle" in t and "$null = $p12.Handle" in t
    assert ".ExitCode" in t and t.count(".ExitCode") <= 3          # chi doc trong Wait-ExitCode (+1 la ghi chu)
    assert "$p2.ExitCode" not in t and "$proc.ExitCode" not in t and "$p3.ExitCode" not in t


def test_ps1_W08_dung_shutdown_only_va_bind_that_va_khong_PASS_gia():
    t = _ps1()
    assert "--shutdown-only" in t and "b7_port_check.py" in t and "Get-PortState" in t
    w08 = t[t.index("# --- W08"):t.index("# --- W09")]
    assert '"PASS"' in w08 and w08.count('"PASS"') == 1               # chi mot duong dan PASS
    assert "$c1 -ne 0" in w08 and "IN_USE" in w08 and "TIEN TRINH CON TON TAI" in w08 and "LOI CONG CU" in w08


def test_ps1_W10_chi_chay_khi_cong_FREE_va_xac_minh_data_dir():
    t = _ps1()
    w10 = t[t.index("# --- W10"):t.index("# --- W11")]
    assert w10.index('$pre.state -ne "FREE"') < w10.index("Start-AppProc")
    assert "restore_check" in w10 and "data_dir" in w10 and "INCONCLUSIVE" in w10


def test_ps1_W03_ENV_INTERFERENCE_va_W11_PASS_WITH_LIMITATION_va_W12_khong_doi_PATH_he_thong():
    t = _ps1()
    assert "INCONCLUSIVE - ENVIRONMENT INTERFERENCE" in t and "b7_classify_pytest.py" in t
    assert "PASS WITH LIMITATION" in t and "S-1-5-32-544" in t
    assert "finally { $env:PATH = $savedPath" in t
    assert "setx" not in t.lower() and "[Environment]::SetEnvironmentVariable" not in t


def test_ps1_toan_ven_cu_phap_co_ban_va_BOM():
    raw = open(PS1, "rb").read()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw
    t = _ps1()
    assert t.count("{") == t.count("}") and t.count("(") == t.count(")")
