"""B7 - kiem thu goi chay thu: tien trinh that (python -m lnm_ui), cong ban, du lieu, Unicode, sao luu/phuc hoi, rui ro da ghi nhan.
Chay duoc tren Linux va Windows (khong dung mang ngoai 127.0.0.1)."""
import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_ui import Client, mkctl, ROOT  # noqa: E402

PY = sys.executable


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


SMOKE = _load("b7_e2e_smoke", "tools/b7_e2e_smoke.py")
BK = _load("lnm_data_backup", "tools/lnm_data_backup.py")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def start(data_dir, port, extra=()):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    return subprocess.Popen([PY, "-m", "lnm_ui", "--data-dir", data_dir, "--port", str(port)] + list(extra), cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def wait_up(port, proc, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=1).read()
            return True
        except Exception:                                   # noqa: BLE001
            time.sleep(0.2)
    return False


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
    return proc.stdout.read().decode("utf-8", "replace") if proc.stdout else ""


# ---------------------------------------------------------------- tien trinh that
def test_toan_bo_quy_trinh_qua_tien_trinh_that_duong_dan_tieng_viet(tmp_path):
    data = str(tmp_path / "Dữ liệu LNM thử" / "dữ liệu")
    port = free_port()
    p = start(data, port)
    try:
        assert wait_up(port, p), "khong khoi dong"
        res = SMOKE.Smoke("http://127.0.0.1:%d" % port).run(data)
        bad = [r for r in res if r["status"] != "PASS"]
        assert not bad, bad
        assert len(res) >= 20
        tok = SMOKE.Smoke("http://127.0.0.1:%d" % port)
        st, b, h = tok.req("/")
        import re
        tok.token = re.search(rb'name="lnm-token" content="([^"]+)"', b).group(1).decode()
        assert tok.jpost("/api/shutdown", {})[0] == 200
        assert p.wait(15) == 0                               # thoat sach sau lenh dong
    finally:
        out = stop(p)
    assert "Traceback" not in out
    s = socket.socket()
    try:
        assert s.connect_ex(("127.0.0.1", port)) != 0        # khong con ai lang nghe: cong da duoc giai phong
    finally:
        s.close()
    assert os.path.isdir(os.path.join(data, "reports"))


def test_cong_ban_bao_loi_gon_ma_thoat_4(tmp_path):
    held = socket.socket()
    held.bind(("127.0.0.1", 0))
    held.listen(1)
    port = held.getsockname()[1]
    try:
        p = start(str(tmp_path / "d"), port)
        out = stop(p) if p.wait(20) is not None else ""
        assert p.returncode == 4, (p.returncode, out)
        assert "Traceback" not in out and str(port) in out
    finally:
        held.close()


def test_chay_hai_ban_cung_cong_ban_thu_hai_bi_tu_choi_ban_dau_van_phuc_vu(tmp_path):
    port = free_port()
    a = start(str(tmp_path / "a"), port)
    try:
        assert wait_up(port, a)
        b = start(str(tmp_path / "b"), port)
        out = stop(b) if b.wait(20) is not None else ""
        assert b.returncode == 4, (b.returncode, out)
        assert a.poll() is None
        assert urllib.request.urlopen("http://127.0.0.1:%d/api/state" % port, timeout=5).status == 200
    finally:
        stop(a)


def test_thu_muc_du_lieu_khong_ghi_duoc_ma_thoat_3(tmp_path):
    f = tmp_path / "la_mot_tep"
    f.write_text("x")
    p = start(str(f / "con"), free_port())
    out = stop(p) if p.wait(20) is not None else ""
    assert p.returncode == 3 and "Traceback" not in out


def test_port_khong_hop_le():
    p = subprocess.run([PY, "-m", "lnm_ui", "--port", "70000"], cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert p.returncode == 2


def test_khoi_dong_khong_tu_quet_mang_hay_ket_noi(tmp_path):
    """Ung dung vua khoi dong chi mo 1 cong nghe 127.0.0.1; khong tao ket noi di (kiem tra qua ma nguon da co o test_ui) va khong chay tac vu."""
    port = free_port()
    p = start(str(tmp_path / "d"), port)
    try:
        assert wait_up(port, p)
        st = json.loads(urllib.request.urlopen("http://127.0.0.1:%d/api/state" % port, timeout=5).read())
        assert st["job"] is None if "job" in st else True
        hist = json.loads(urllib.request.urlopen("http://127.0.0.1:%d/api/history" % port, timeout=5).read())
        assert hist["runs"] == []
    finally:
        stop(p)


# ---------------------------------------------------------------- loi tai hien: snapshot_id trung trong cung mot giay
def test_chay_lien_tiep_trong_cung_giay_khong_lam_hong_snapshot_nhieu_subnet(tmp_path):
    from lnm_ui.app_core import AppController
    c = AppController(str(tmp_path / "d"))
    try:
        c.select_profile("single")
        sid = c.subnets()["subnets"][0]["subnet_id"]
        c.start_run([sid]); c.wait(60)
        c.select_profile("multi")
        ids = [s["subnet_id"] for s in c.subnets()["subnets"]]
        c.start_run(ids); c.wait(60)
        assert c.multi_view()["integrity"] == "OK"
        assert c.snapshot_view(sid)["integrity"] == "OK"
        sn = [x["snapshot_id"] for x in c.history()["snapshots"] if x["subnet_id"] == sid]
        assert len(sn) == len(set(sn)) == 2
    finally:
        c.close()


# ---------------------------------------------------------------- rui ro da ghi nhan
def test_commonpath_loi_valueerror_tra_400_khong_phai_500(tmp_path, monkeypatch):
    cl = Client(mkctl(tmp_path))
    try:
        monkeypatch.setattr(os.path, "commonpath", lambda paths: (_ for _ in ()).throw(ValueError("Paths don't have the same drive")))
        st, b, h = cl.req("/api/download?path=export-x/a.csv")
        assert st in (400, 404), st
    finally:
        cl.close()


def test_ntpath_khac_o_dia_gay_valueerror_xac_nhan_co_che():
    import ntpath
    with pytest.raises(ValueError):
        ntpath.commonpath(["D:\\x", "C:\\data\\reports"])
    assert ntpath.join("C:\\data\\reports", "D:", "x").startswith("D:")      # phan tu 'D:' doi o dia


def test_windows_khong_dung_SO_REUSEADDR_de_tranh_gop_cong(monkeypatch):
    from lnm_ui import server as S
    calls = []

    class FakeSock:
        def setsockopt(self, lvl, opt, val):
            calls.append((lvl, opt, val))

        def bind(self, addr):
            pass

        def getsockname(self):
            return ("127.0.0.1", 1)

    monkeypatch.setattr(S, "_is_windows", lambda: True)
    srv = S.LnmServer.__new__(S.LnmServer)
    srv.socket = FakeSock()
    srv.server_address = ("127.0.0.1", 0)
    S.LnmServer.server_bind(srv)
    assert not any(o == socket.SO_REUSEADDR and v for _, o, v in calls)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        assert any(o == socket.SO_EXCLUSIVEADDRUSE and v for _, o, v in calls)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="khong co symlink")
def test_symlink_trong_thu_muc_bao_cao_ghi_nhan_hanh_vi_hien_tai(tmp_path):
    """GHI NHAN (khong phai khuyen nghi): abspath khong phan giai symlink nen mot lien ket do nguoi co quyen ghi vao thu muc du lieu
    tao ra se duoc tai ve. Giao dien khong co chuc nang tao lien ket; nguoi co quyen ghi thu muc du lieu da doc duoc tep do truc tiep."""
    out = tmp_path / "ngoai.txt"
    out.write_text("NOI-DUNG-NGOAI")
    cl = Client(mkctl(tmp_path))
    try:
        rd = cl.ctl.reports_dir
        os.makedirs(os.path.join(rd, "export-x"), exist_ok=True)
        try:
            os.symlink(str(out), os.path.join(rd, "export-x", "lk.txt"))
        except OSError:
            pytest.skip("khong du quyen tao symlink")
        st, b, h = cl.req("/api/download?path=export-x/lk.txt")
        assert st in (200, 404)
        # khong co endpoint nao cho phep tao symlink / ghi tep tuy y:
        for p in ("/api/write", "/api/upload", "/api/file"):
            assert cl.req(p, body={})[0] in (404, 403)
    finally:
        cl.close()


# ---------------------------------------------------------------- sao luu / phuc hoi
def _mkdata(tmp_path):
    d = tmp_path / "du lieu"
    (d / "store").mkdir(parents=True)
    (d / "reports" / "export-1").mkdir(parents=True)
    (d / "store" / "a.json").write_text('{"x": "Việt"}', encoding="utf-8")
    (d / "reports" / "export-1" / "r.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    return d


def test_sao_luu_phuc_hoi_dung_va_khong_ghi_de(tmp_path):
    d = _mkdata(tmp_path)
    out, n = BK.backup(str(d), str(tmp_path / "bak"))
    assert n == 2 and os.path.isfile(out)
    assert BK.verify(out) == 2
    out2, _ = BK.backup(str(d), str(tmp_path / "bak"))
    assert out2 != out
    t = tmp_path / "khoiphuc"
    assert BK.restore(out, str(t)) == 2
    assert (t / "store" / "a.json").read_text(encoding="utf-8") == '{"x": "Việt"}'
    with pytest.raises(BK.SystemExit_) as e:                    # khong ghi de du lieu co san
        BK.restore(out, str(t))
    assert e.value.code == 2
    assert (t / "reports" / "export-1" / "r.csv").read_text() == "a,b\n1,2\n"


def test_sao_luu_tu_choi_dich_nam_trong_du_lieu_va_goi_hong(tmp_path):
    d = _mkdata(tmp_path)
    with pytest.raises(BK.SystemExit_) as e:
        BK.backup(str(d), str(d / "reports"))
    assert e.value.code == 2
    out, _ = BK.backup(str(d), str(tmp_path / "bak"))
    bad = tmp_path / "hong.zip"
    with zipfile.ZipFile(out) as zi, zipfile.ZipFile(bad, "w") as zo:
        for n in zi.namelist():
            data = zi.read(n)
            zo.writestr(n, data + b"X" if n.endswith("a.json") else data)
    with pytest.raises(BK.SystemExit_) as e:
        BK.verify(str(bad))
    assert e.value.code == 3
    assert not os.path.exists(tmp_path / "x_khoiphuc") and BK.main(["restore", "--zip", str(bad), "--data-dir", str(tmp_path / "x_khoiphuc")]) == 3


def test_phuc_hoi_chong_zip_slip(tmp_path):
    z = tmp_path / "ac.zip"
    import hashlib
    data = b"x"
    man = {"format": 1, "files": {"../thoat.txt": hashlib.sha256(data).hexdigest()}}
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("data/../thoat.txt", data)
        zf.writestr("MANIFEST.json", json.dumps(man))
    rc = BK.main(["restore", "--zip", str(z), "--data-dir", str(tmp_path / "t")])
    assert rc == 3 and not (tmp_path / "thoat.txt").exists()


def test_du_lieu_phuc_hoi_mo_lai_duoc_trong_ung_dung(tmp_path):
    from lnm_ui.app_core import AppController
    c = AppController(str(tmp_path / "d1"))
    c.select_profile("single")
    sid = c.subnets()["subnets"][0]["subnet_id"]
    c.start_run([sid]); c.wait(60)
    c.close()
    out, _ = BK.backup(str(tmp_path / "d1"), str(tmp_path / "bak"))
    BK.restore(out, str(tmp_path / "d2"))
    c2 = AppController(str(tmp_path / "d2"))
    try:
        assert c2.snapshot_view(sid)["integrity"] == "OK"
        assert len(c2.history()["runs"]) == 1
    finally:
        c2.close()


# ---------------------------------------------------------------- run_lnm.bat (kiem tra tinh)
def test_run_lnm_bat_tinh():
    raw = open(os.path.join(ROOT, "run_lnm.bat"), "rb").read()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    t = raw.decode("ascii")
    assert "py -3" in t and "version_info >= (3,9)" in t and "--data-dir" in t and "LNM_NO_BROWSER" in t and "LNM_NONINTERACTIVE" in t
    assert "runas" not in t.lower() and "powershell" not in t.lower()
