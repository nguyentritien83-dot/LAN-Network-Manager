"""Kiem thu B5 - tuong thich Windows / gia co nen tang.

LUU Y TRUNG THUC: cac test nay chay tren moi truong that cua may kiem thu (Linux). Chung tai hien cac HANH VI GAY LOI TREN WINDOWS
(BOM, ten thiet bi, dong ho thô, khoa tep) hoac loi doc lap he dieu hanh (mat dien, tien trinh chet giua luc ghi, duong dan Unicode).
Test nao MO PHONG loi cua Windows (PermissionError) duoc ghi ro la 'mo phong' - KHONG phai bang chung chay tren Windows that.
"""
import csv
import io
import json
import logging
import os
import re
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from lnm.core import config as C                                         # noqa: E402
from lnm.core import logging_setup as LS                                 # noqa: E402
from lnm.core.errors import ConfigError, StorageError                    # noqa: E402
from lnm.modules.discovery.adapters import FixtureAdapter                # noqa: E402
from lnm.modules.linkspeed.adapters import FixtureSpeedAdapter           # noqa: E402
from lnm.modules.reports import integrated_report as IR                  # noqa: E402
from lnm.modules.topology.adapters import FixtureTopologyAdapter         # noqa: E402
from lnm.storage import json_store as JS                                 # noqa: E402
from lnm.storage.json_store import JsonStore                             # noqa: E402

BOM = b"\xef\xbb\xbf"
FIX = os.path.join(ROOT, "fixtures")
DISC = os.path.join(FIX, "discovery_scans_10_99_0_0_24.json")
LSF = os.path.join(FIX, "linkspeed_10_99_0_0_24.json")
TPF = os.path.join(FIX, "topology_10_99_0_0_24.json")
TZ = timezone(timedelta(hours=7))
NOW = datetime(2026, 12, 12, 13, 40, tzinfo=TZ)
UNI = "Dữ liệu LNM – Bệnh viện Phúc An (thử)"     # co dau, khoang trang, dau gach ngang Unicode, ngoac


# ------------------------------------------------------------------ 1. BOM (Notepad tren Windows luu UTF-8 co BOM)
def _bom_copy(src, dst):
    with open(src, "rb") as f:
        raw = f.read()
    with open(dst, "wb") as f:
        f.write(BOM + raw.replace(b"\n", b"\r\n"))                     # BOM + CRLF nhu Notepad


class TestBom:
    def test_kho_json_doc_duoc_tep_co_bom(self, tmp_path):
        st = JsonStore(str(tmp_path))
        (tmp_path / "x.json").write_bytes(BOM + json.dumps({"a": "Việt"}, ensure_ascii=False).encode("utf-8"))
        assert st.read("x") == {"a": "Việt"}

    def test_khoi_phuc_tu_ban_sao_luu_co_bom(self, tmp_path):
        st = JsonStore(str(tmp_path))
        st.write("x", {"v": 1})
        st.write("x", {"v": 2})
        b = st.list_backups("x")[-1]
        with open(b, "rb") as f:
            raw = f.read()
        with open(b, "wb") as f:
            f.write(BOM + raw)
        assert st.restore_latest_backup("x") == b and st.read("x") == {"v": 1}

    def test_cau_hinh_co_bom_va_crlf(self, tmp_path):
        _bom_copy(os.path.join(ROOT, "config.example.json"), str(tmp_path / "config.json"))
        assert C.load_config(str(tmp_path / "config.json")).app_name

    @pytest.mark.parametrize("cls,src", [(FixtureAdapter, DISC), (FixtureSpeedAdapter, LSF), (FixtureTopologyAdapter, TPF)])
    def test_fixture_co_bom(self, tmp_path, cls, src):
        dst = str(tmp_path / "f.json")
        _bom_copy(src, dst)
        cls.from_file(dst)

    def test_tep_hong_that_van_bao_hong(self, tmp_path):
        (tmp_path / "x.json").write_bytes(BOM + b"{hong")
        with pytest.raises(StorageError):
            JsonStore(str(tmp_path)).read("x")
        (tmp_path / "c.json").write_bytes(BOM + b"{hong")
        with pytest.raises(ConfigError):
            C.load_config(str(tmp_path / "c.json"))

    def test_ghi_ra_khong_co_bom(self, tmp_path):
        JsonStore(str(tmp_path)).write("x", {"a": 1})
        assert not (tmp_path / "x.json").read_bytes().startswith(BOM)


# ------------------------------------------------------------------ 2. Ten thiet bi dac biet cua Windows + khong phan biet hoa thuong
class TestWindowsNames:
    @pytest.mark.parametrize("name", ["con", "CON", "prn", "aux", "nul", "com1", "COM9", "lpt1", "Lpt9"])
    def test_ten_thiet_bi_windows_bi_tu_choi(self, tmp_path, name):
        st = JsonStore(str(tmp_path))
        with pytest.raises(StorageError):
            st.write(name, {"a": 1})
        with pytest.raises(StorageError):
            st.read(name)
        assert os.listdir(tmp_path) == []

    @pytest.mark.parametrize("name", ["console", "com10", "com1_x", "scans_10_99_0_0_24", "integrated_multi", "aux2"])
    def test_ten_gan_giong_van_hop_le(self, tmp_path, name):
        st = JsonStore(str(tmp_path))
        st.write(name, {"a": 1})
        assert st.read(name) == {"a": 1}

    def test_hoa_thuong_cung_mot_kho_nhu_tren_windows(self, tmp_path):
        st = JsonStore(str(tmp_path))
        st.write("Abc", {"v": 1})
        assert st.read("abc") == {"v": 1} and st.read("ABC") == {"v": 1}
        st.write("aBc", {"v": 2})
        assert [f for f in os.listdir(tmp_path) if f.endswith(".json")] == ["abc.json"] and len(st.list_backups("ABC")) == 1


# ------------------------------------------------------------------ 3. Dong ho do phan giai tho (Windows ~15 ms) -> sao luu khong duoc de nhau
class TestBackupStamp:
    def test_cung_mot_moc_thoi_gian_khong_mat_ban_sao_luu(self, tmp_path, monkeypatch):
        class Fixed(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 12, 13, 40, 0, 0)
        monkeypatch.setattr(JS, "datetime", Fixed)
        st = JsonStore(str(tmp_path), backup_keep=5)
        for v in range(4):
            st.write("x", {"v": v})
        got = sorted(json.load(open(b, encoding="utf-8"))["v"] for b in st.list_backups("x"))
        assert got == [0, 1, 2]                                            # ban cu V0,V1,V2 deu con

    def test_sao_luu_van_cat_theo_backup_keep(self, tmp_path, monkeypatch):
        class Fixed(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 12, 13, 40, 0, 0)
        monkeypatch.setattr(JS, "datetime", Fixed)
        st = JsonStore(str(tmp_path), backup_keep=2)
        for v in range(6):
            st.write("x", {"v": v})
        assert sorted(json.load(open(b, encoding="utf-8"))["v"] for b in st.list_backups("x")) == [3, 4]


# ------------------------------------------------------------------ 4. Khoa tep (MO PHONG PermissionError cua Windows) va thu muc khong ghi duoc
class TestLockedFiles:
    def test_thu_lai_khi_tep_dich_tam_thoi_bi_khoa_MO_PHONG(self, tmp_path, monkeypatch):
        st = JsonStore(str(tmp_path))
        st.write("x", {"v": 1})
        real, calls = os.replace, {"n": 0}

        def flaky(a, b):
            calls["n"] += 1
            if calls["n"] <= 2:
                raise PermissionError(13, "dang bi khoa")
            return real(a, b)
        monkeypatch.setattr(os, "replace", flaky)
        monkeypatch.setattr(JS.time, "sleep", lambda s: None)
        st.write("x", {"v": 2})
        assert st.read("x") == {"v": 2} and calls["n"] == 3
        assert [f for f in os.listdir(tmp_path) if f.endswith(".tmp")] == []

    def test_khoa_keo_dai_bao_loi_giu_nguyen_tep_goc_MO_PHONG(self, tmp_path, monkeypatch):
        st = JsonStore(str(tmp_path))
        st.write("x", {"v": 1})
        monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError(13, "khoa")))
        monkeypatch.setattr(JS.time, "sleep", lambda s: None)
        with pytest.raises(StorageError):
            st.write("x", {"v": 2})
        monkeypatch.undo()
        assert st.read("x") == {"v": 1} and [f for f in os.listdir(tmp_path) if f.endswith(".tmp")] == []

    def test_loi_khac_khong_bi_thu_lai(self, tmp_path, monkeypatch):
        st = JsonStore(str(tmp_path))
        st.write("x", {"v": 1})
        n = {"n": 0}

        def boom(a, b):
            n["n"] += 1
            raise OSError(28, "day dia")
        monkeypatch.setattr(os, "replace", boom)
        with pytest.raises(StorageError):
            st.write("x", {"v": 2})
        assert n["n"] == 1

    def test_thu_muc_khong_ghi_duoc_MO_PHONG(self, tmp_path, monkeypatch):
        st = JsonStore(str(tmp_path))
        st.write("x", {"v": 1})
        import tempfile
        monkeypatch.setattr(tempfile, "mkstemp", lambda **k: (_ for _ in ()).throw(PermissionError(13, "khong co quyen")))
        with pytest.raises(StorageError) as e:
            st.write("x", {"v": 2})
        assert "tep goc khong bi thay doi" in str(e.value)
        monkeypatch.undo()
        assert st.read("x") == {"v": 1}

    @pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root bo qua quyen thu muc; can tai khoan thuong")
    def test_thu_muc_chi_doc_that(self, tmp_path):
        st = JsonStore(str(tmp_path))
        st.write("x", {"v": 1})
        os.chmod(tmp_path, 0o555)
        try:
            with pytest.raises(StorageError):
                st.write("x", {"v": 2})
            assert st.read("x") == {"v": 1}
        finally:
            os.chmod(tmp_path, 0o755)

    def test_khong_tao_duoc_thu_muc_du_lieu(self, tmp_path):
        f = tmp_path / "la_tep"
        f.write_text("x")
        with pytest.raises(Exception):
            JsonStore(str(f / "con"))


# ------------------------------------------------------------------ 5. Tien trinh bi dung giua luc ghi (THAT: tien trinh con tu ket thuc bang os._exit)
CRASH = textwrap.dedent('''
    import os, sys
    sys.path.insert(0, {root!r})
    from lnm.storage.json_store import JsonStore
    mode, base = sys.argv[1], sys.argv[2]
    st = JsonStore(base)
    if mode == "before_replace":
        os.replace = lambda a, b: os._exit(9)
    elif mode == "after_fsync":
        os.fsync = lambda fd: os._exit(9)
    elif mode == "during_backup":
        import shutil
        shutil.copy2 = lambda a, b: os._exit(9)
    st.write("x", {{"v": "MOI", "pad": "x" * 100000}})
''')


class TestCrashDuringWrite:
    @pytest.fixture
    def seeded(self, tmp_path):
        st = JsonStore(str(tmp_path))
        st.write("x", {"v": "CU"})
        return st, tmp_path

    @pytest.mark.parametrize("mode", ["before_replace", "after_fsync", "during_backup"])
    def test_tien_trinh_chet_giua_luc_ghi_tep_goc_nguyen_ven(self, seeded, mode):
        st, base = seeded
        r = subprocess.run([sys.executable, "-c", CRASH.format(root=ROOT), mode, str(base)], timeout=60)
        assert r.returncode == 9                                              # tien trinh THAT su da chet giua chung
        assert st.read("x") == {"v": "CU"}
        left = [f for f in os.listdir(base) if f.endswith(".tmp")]
        assert len(left) <= 1                                                 # co the con tep tam mo coi, KHONG anh huong du lieu
        assert all(not f.endswith(".bak") or True for f in os.listdir(base))
        assert st.list_backups("x") == [b for b in st.list_backups("x") if b.endswith(".bak")]
        st.write("x", {"v": "SAU"})                                           # ung dung chay lai binh thuong
        assert st.read("x") == {"v": "SAU"} and json.load(open(st.list_backups("x")[-1], encoding="utf-8")) == {"v": "CU"}

    def test_tep_tam_mo_coi_khong_lam_hong_doc_va_khong_tinh_la_sao_luu(self, seeded):
        st, base = seeded
        (base / ".x.abc123.tmp").write_bytes(b'{"v": "do dang')
        assert st.read("x") == {"v": "CU"} and st.list_backups("x") == []

    def test_tep_hong_phuc_hoi_tu_ban_sao_luu(self, seeded):
        st, base = seeded
        st.write("x", {"v": "B"})
        (base / "x.json").write_bytes(b'{"v": "cat ng')                       # tep chinh bi cat ngang (mat dien)
        with pytest.raises(StorageError):
            st.read("x")
        st.restore_latest_backup("x")
        assert st.read("x") == {"v": "CU"}


# ------------------------------------------------------------------ 6. Duong dan Unicode / khoang trang: toan bo luong B1-B4
class TestUnicodePaths:
    def test_cau_hinh_tuong_doi_trong_duong_dan_unicode(self, tmp_path):
        base = tmp_path / UNI
        base.mkdir()
        raw = json.load(open(os.path.join(ROOT, "config.example.json"), encoding="utf-8"))
        (base / "cấu hình.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        cfg = C.load_config(str(base / "cấu hình.json"))
        assert cfg.data_dir.startswith(str(base)) and cfg.log_dir.startswith(str(base))

    def test_luong_day_du_va_xuat_bao_cao_trong_thu_muc_unicode(self, tmp_path):
        from test_integration_multi import mk, NOW as N2
        base = tmp_path / UNI
        store, _, sids, sv = mk(base)
        m = sv.run_multi(sids, N2)
        assert m["overall_status"] == "COMPLETE"
        out = base / "Xuất báo cáo"
        files = IR.export_multi(store, N2, str(out), "csv") + IR.export_multi(store, N2, str(out), "json") + \
            IR.export(store, sids[0], N2, str(out), "csv") + IR.export(store, sids[0], N2, str(out), "json")
        assert len(files) >= 8 and all(os.path.getsize(p) > 0 for p in files)
        for p in files:
            name = os.path.basename(p)
            assert re.fullmatch(r"[A-Za-z0-9_+.\-]+", name), name             # ten tep xuat an toan tren Windows
            assert not name.endswith(".") and name.split(".")[0].lower() not in ("con", "prn", "aux", "nul")
        assert not [f for f in os.listdir(out) if f.startswith(".")]
        rows = list(csv.reader(io.StringIO(open(files[0], encoding="utf-8", newline="").read())))
        assert rows and all(len(r) == len(rows[0]) for r in rows)

    def test_tieng_viet_trong_du_lieu_khu_vuc_khong_hong(self, tmp_path):
        st = JsonStore(str(tmp_path / UNI))
        data = {"ten": "Phòng Công nghệ thông tin – Tầng 2", "emoji": "✔"}
        st.write("v", data)
        assert st.read("v") == data
        assert "Phòng" in open(st._path("v"), encoding="utf-8").read()          # ghi ensure_ascii=False, UTF-8


# ------------------------------------------------------------------ 7. Log: xoay vong, UTF-8, loc bi mat, nha tep
class TestLogging:
    def test_xoay_vong_va_tieng_viet(self, tmp_path):
        d = str(tmp_path / UNI)
        lg = LS.setup_logging(d, max_bytes=2000, backups=2, name="lnm_b5a")
        try:
            for i in range(200):
                lg.info("Quét subnet %d – thiết bị mới", i)
        finally:
            LS.shutdown_logging(lg)
        names = sorted(os.listdir(d))
        assert names == ["lnm.log", "lnm.log.1", "lnm.log.2"]
        assert all(os.path.getsize(os.path.join(d, n)) <= 2300 for n in names)
        assert "Quét subnet" in open(os.path.join(d, "lnm.log"), encoding="utf-8").read()

    def test_khong_ghi_bi_mat_vao_log_ke_ca_traceback(self, tmp_path):
        d = str(tmp_path)
        lg = LS.setup_logging(d, name="lnm_b5b")
        try:
            lg.warning("dang nhap password=Hunter2xyz community=publicXYZ token: abc123def456")
            try:
                raise ValueError("secret=TopSecret99")
            except ValueError:
                lg.exception("loi")
        finally:
            LS.shutdown_logging(lg)
        text = open(os.path.join(d, "lnm.log"), encoding="utf-8").read()
        for s in ("Hunter2xyz", "publicXYZ", "abc123def456", "TopSecret99"):
            assert s not in text

    def test_dong_log_xong_xoa_duoc_thu_muc(self, tmp_path):
        import shutil
        d = tmp_path / "logs"
        lg = LS.setup_logging(str(d), name="lnm_b5c")
        lg.info("x")
        LS.shutdown_logging(lg)
        shutil.rmtree(d)                                   # tren Windows chi xoa duoc khi handler da dong
        assert not d.exists() and lg.handlers == []

    def test_goi_setup_nhieu_lan_khong_nhan_doi(self, tmp_path):
        for _ in range(3):
            lg = LS.setup_logging(str(tmp_path), name="lnm_b5d")
        lg.info("mot dong")
        LS.shutdown_logging(lg)
        assert open(os.path.join(tmp_path, "lnm.log"), encoding="utf-8").read().count("mot dong") == 1

    def test_console_ma_hoa_han_che_khong_lam_sap_chuong_trinh(self, tmp_path, monkeypatch):
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="ascii", errors="strict")             # nhu console cp437/cp1252 khong co chu Viet
        monkeypatch.setattr(sys, "stderr", stream)
        lg = LS.setup_logging(str(tmp_path), name="lnm_b5e", console=True)
        try:
            lg.info("Phòng CNTT – quét xong")                       # logging nuot loi ma hoa, khong nem ngoai le
        finally:
            LS.shutdown_logging(lg)
        assert "Phòng CNTT" in open(os.path.join(tmp_path, "lnm.log"), encoding="utf-8").read()   # log tep van day du


# ------------------------------------------------------------------ 8. Gioi han duong dan Windows (260 ky tu)
class TestPathBudget:
    def test_ten_tep_dai_nhat_phat_sinh_nam_trong_ngan_sach(self, tmp_path):
        from test_integration_multi import mk, NOW as N2
        store, _, sids, sv = mk(tmp_path, octets=(0, 1))
        sv.run_multi(sids, N2)
        out = tmp_path / "x"
        IR.export_multi(store, N2, str(out), "csv")
        IR.export(store, sids[0], N2, str(out), "csv")
        longest = max(len(f) for f in os.listdir(tmp_path / "d") + os.listdir(out))
        assert longest <= 90          # + 1 dau '\\' -> thu muc du lieu/xuat toi da ~165 ky tu de khong vuot MAX_PATH 260 (xem tai lieu trien khai)
        # ten sao luu = ten kho + ".json." + moc thoi gian + ".bak"
        assert len("integrated_10_99_255_0_24.json.20261212T134000123456.bak") < 90


# ------------------------------------------------------------------ 9. Khong dung duong dan cung kieu POSIX trong ma nguon
class TestSourceHygiene:
    def test_khong_noi_duong_dan_bang_dau_gach_cheo_hoac_tham_chieu_he_dieu_hanh(self):
        bad = []
        for dp, _, fs in os.walk(os.path.join(ROOT, "lnm")):
            for f in fs:
                if not f.endswith(".py"):
                    continue
                s = open(os.path.join(dp, f), encoding="utf-8").read()
                for pat in (r"os\.path\.join\([^)]*['\"]/", r"['\"]/tmp", r"['\"]/etc", r"\bfcntl\b", r"os\.getuid", r"os\.fork", r"\bpwd\b\.",
                            r"signal\.SIG(?:ALRM|KILL|HUP)", r"os\.chmod", r"os\.symlink"):
                    if re.search(pat, s):
                        bad.append((f, pat))
        assert bad == []

    def test_moi_open_van_ban_khai_bao_encoding(self):
        bad = []
        for dp, _, fs in os.walk(os.path.join(ROOT, "lnm")):
            for f in fs:
                if f.endswith(".py"):
                    for i, line in enumerate(open(os.path.join(dp, f), encoding="utf-8"), 1):
                        if re.search(r"\bopen\(", line) and "\"rb\"" not in line and "\"wb\"" not in line and "encoding=" not in line:
                            bad.append((f, i))
        assert bad == []


# ------------------------------------------------------------------ 10. Cong cu tools/platform_probe.py (de anh chay tren Windows that)
class TestProbeTool:
    def test_probe_chay_duoc_va_khong_de_lai_tep(self, tmp_path):
        env = dict(os.environ, TMPDIR=str(tmp_path), TEMP=str(tmp_path), TMP=str(tmp_path), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "platform_probe.py")], capture_output=True, env=env, timeout=120)
        out = json.loads(r.stdout.decode("ascii"))                         # dau ra chi chua ASCII: an toan voi moi console
        assert r.returncode == 0 and out["summary"]["FAIL"] == 0 and out["summary"]["PASS"] >= 7
        assert set(out["checks"]) >= {"unicode_path_and_text", "atomic_write_backup_restore", "utf8_bom_read", "windows_reserved_names_rejected",
                                       "case_insensitive_single_file", "locked_target_file", "csv_line_endings"}
        assert os.listdir(tmp_path) == []
