"""B5 - kiem thu CHI CHAY TREN WINDOWS THAT (VM). Tren he dieu hanh khac: tu dong BO QUA (khong tinh la PASS).

Khong dung mock: khoa tep = tien trinh thu hai that giu handle; ACL = icacls that tren thu muc tam. Phan ACL chi chay khi dat bien
moi truong LNM_VM_ACL_TESTS=1 (chi dat TRONG may ao kiem thu; khong chay tren may host/may that cua benh vien).
"""
import json
import os
import subprocess
import sys
import textwrap
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lnm.core.errors import StorageError          # noqa: E402
from lnm.storage.json_store import JsonStore      # noqa: E402

win = pytest.mark.skipif(sys.platform != "win32", reason="chi chay tren Windows that")
acl = pytest.mark.skipif(sys.platform != "win32" or os.environ.get("LNM_VM_ACL_TESTS") != "1",
                         reason="can Windows that + LNM_VM_ACL_TESTS=1 (chi trong VM)")

HOLDER = textwrap.dedent('''
    import sys, time
    h = open(sys.argv[1], "rb")          # giu handle mo khong cho phep xoa/doi ten (mac dinh cua Windows)
    open(sys.argv[2], "w").write("ready")
    time.sleep(float(sys.argv[3]))
''')


def _hold(target, ready, seconds):
    p = subprocess.Popen([sys.executable, "-c", HOLDER, target, ready, str(seconds)])
    for _ in range(100):
        if os.path.exists(ready):
            return p
        time.sleep(0.1)
    p.kill()
    raise AssertionError("tien trinh giu tep khong khoi dong")


@win
class TestRealLock:
    def test_tep_bi_tien_trinh_khac_giu_ghi_that_bai_nhung_tep_goc_nguyen_ven(self, tmp_path):
        st = JsonStore(str(tmp_path / "d"))
        st.write("x", {"v": 1})
        p = _hold(st._path("x"), str(tmp_path / "ready"), 8)
        try:
            with pytest.raises(StorageError):
                st.write("x", {"v": 2})
            assert [f for f in os.listdir(st.base_dir) if f.endswith(".tmp")] == []
            assert st.read("x") == {"v": 1}
        finally:
            p.kill()
            p.wait()

    def test_khoa_nha_giua_chung_thi_ghi_thanh_cong_nho_thu_lai(self, tmp_path):
        st = JsonStore(str(tmp_path / "d"))
        st.write("x", {"v": 1})
        p = _hold(st._path("x"), str(tmp_path / "ready"), 0.15)       # nha sau ~0.15s < tong thoi gian thu lai (~0.4s)
        try:
            st.write("x", {"v": 2})
        finally:
            p.wait()
        assert st.read("x") == {"v": 2}

    def test_sau_khi_that_bai_vi_khoa_lan_ghi_ke_tiep_van_thanh_cong(self, tmp_path):
        st = JsonStore(str(tmp_path / "d"))
        st.write("x", {"v": 1})
        p = _hold(st._path("x"), str(tmp_path / "ready"), 1)
        try:
            with pytest.raises(StorageError):
                st.write("x", {"v": 2})
        finally:
            p.wait()
        st.write("x", {"v": 3})
        assert st.read("x") == {"v": 3}


@win
class TestRealWindowsBehaviour:
    def test_ten_thiet_bi_that_su_khong_tao_duoc_tep_tren_windows(self, tmp_path):
        st = JsonStore(str(tmp_path))
        with pytest.raises(StorageError):
            st.write("con", {})

    def test_hoa_thuong_that_su_cung_mot_tep(self, tmp_path):
        (tmp_path / "Abc.txt").write_text("1")
        assert (tmp_path / "abc.TXT").exists()                          # xac nhan he thong tep khong phan biet hoa/thuong
        st = JsonStore(str(tmp_path / "d"))
        st.write("Abc", {"v": 1})
        st.write("abC", {"v": 2})
        assert len([f for f in os.listdir(st.base_dir) if f.lower().endswith(".json")]) == 1 and st.read("ABC") == {"v": 2}

    def test_bom_notepad_that(self, tmp_path):
        (tmp_path / "x.json").write_bytes(b"\xef\xbb\xbf" + json.dumps({"a": "Vi\u1ec7t"}, ensure_ascii=False).encode("utf-8").replace(b"\n", b"\r\n"))
        assert JsonStore(str(tmp_path)).read("x") == {"a": "Vi\u1ec7t"}

    def test_tien_trinh_chet_giua_luc_ghi(self, tmp_path):
        code = ("import os,sys\nsys.path.insert(0,%r)\nfrom lnm.storage.json_store import JsonStore\n"
                "st=JsonStore(sys.argv[1])\nos.replace=lambda a,b: os._exit(9)\nst.write('x',{'v':'MOI'})\n" % ROOT)
        st = JsonStore(str(tmp_path / "d"))
        st.write("x", {"v": "CU"})
        r = subprocess.run([sys.executable, "-c", code, st.base_dir], timeout=60)
        assert r.returncode == 9 and st.read("x") == {"v": "CU"}
        st.write("x", {"v": "SAU"})
        assert st.read("x") == {"v": "SAU"}


@acl
class TestRealAcl:
    def _deny(self, d):
        user = os.environ["USERNAME"]
        subprocess.run(["icacls", d, "/deny", "%s:(WD,AD)" % user], check=True, capture_output=True)    # cam tao tep/thu muc con trong d
        return user

    def test_thu_muc_bi_cam_ghi_that(self, tmp_path):
        assert os.environ.get("USERNAME")
        d = str(tmp_path / "ro")
        st = JsonStore(d)
        st.write("x", {"v": 1})
        user = self._deny(d)
        try:
            with pytest.raises(StorageError):
                st.write("x", {"v": 2})
            assert st.read("x") == {"v": 1}
        finally:
            subprocess.run(["icacls", d, "/remove:d", user], check=True, capture_output=True)
        st.write("x", {"v": 3})
        assert st.read("x") == {"v": 3}
