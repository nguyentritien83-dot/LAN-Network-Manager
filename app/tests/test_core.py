"""Kiem thu B1: cau hinh, log (khong lo bi mat), registry, kho JSON (ghi nguyen tu), do doc lap."""
import io
import json
import logging
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.core import config as C                      # noqa: E402
from lnm.core import logging_setup as L               # noqa: E402
from lnm.core.errors import ConfigError, ModuleError, StorageError   # noqa: E402
from lnm.core.registry import ModuleRegistry, ModuleSpec, ModuleState   # noqa: E402
from lnm.storage import json_store as J               # noqa: E402


# ---------------------------------------------------------------- cau hinh
class TestConfig:
    def test_mac_dinh_an_toan(self):
        c = C.parse_config({})
        assert c.read_only is True and c.allow_network is False
        assert c.module_enabled("discovery") is False

    def test_tep_mau_hop_le_va_moi_module_tat(self):
        c = C.load_config(os.path.join(ROOT, "config.example.json"))
        assert c.allow_network is False
        assert len(c.modules) == 7
        assert not any(c.module_enabled(n) for n in c.modules)

    def test_tu_choi_truong_la(self):
        with pytest.raises(ConfigError):
            C.parse_config({"foo": 1})

    def test_tu_choi_bi_mat_va_khong_lo_gia_tri(self):
        with pytest.raises(ConfigError) as e:
            C.parse_config({"modules": {"switch": {"enabled": False}}, "snmp": {"auth_key": "TopSecretValue1"}})
        assert "TopSecretValue1" not in str(e.value)
        assert "snmp.auth_key" in str(e.value)

    def test_tu_choi_bi_mat_long_nhau_trong_danh_sach(self):
        with pytest.raises(ConfigError):
            C.parse_config({"modules": [{"password": "x"}]})

    @pytest.mark.parametrize("bad", [
        {"read_only": False}, {"read_only": "true"}, {"allow_network": "yes"}, {"log_level": "LOUD"},
        {"backup_keep": 0}, {"backup_keep": True}, {"backup_keep": 99}, {"app_name": ""},
        {"modules": {"Bad Name": {"enabled": True}}}, {"modules": {"x": {"enabled": "1"}}},
        {"modules": {"x": {"enabled": True, "extra": 1}}}, {"modules": []},
    ])
    def test_gia_tri_sai(self, bad):
        with pytest.raises(ConfigError):
            C.parse_config(bad)

    def test_tep_thieu_va_json_hong(self, tmp_path):
        with pytest.raises(ConfigError):
            C.load_config(str(tmp_path / "khong_co.json"))
        p = tmp_path / "hong.json"
        p.write_text("{khong phai json", encoding="utf-8")
        with pytest.raises(ConfigError):
            C.load_config(str(p))

    def test_duong_dan_tuong_doi_tinh_theo_thu_muc_cau_hinh(self, tmp_path):
        p = tmp_path / "config.json"
        p.write_text(json.dumps({"data_dir": "d", "log_dir": "l"}), encoding="utf-8")
        c = C.load_config(str(p))
        assert c.data_dir == os.path.join(str(tmp_path), "d")
        assert c.log_dir == os.path.join(str(tmp_path), "l")

    def test_module_chua_khai_bao_mac_dinh_tat(self):
        c = C.parse_config({"modules": {"a": {"enabled": True}}})
        assert c.module_enabled("a") is True
        assert c.module_enabled("khong_co") is False


# ---------------------------------------------------------------- log
SECRETS = [
    "SuperSecret123", "AuthKey-XYZ-1", "PrivKey-ABC-2", "P@ssw0rd!Q", "tok_123456abc",
    "abc.def.ghi-123456", "PubCommunity9", "UrlPass77", "AuthPassX1", "PrivPassY2",
    "ExcSecret55", "ArgSecret66", "KeyValueQ77", "ApiKeyZ88",
]


def _emit_samples(log):
    log.info("dang nhap password=SuperSecret123 xong")
    log.info("cfg %s", {"snmp_auth_key": "AuthKey-XYZ-1", "priv_key": "PrivKey-ABC-2"})
    log.info('json {"password": "P@ssw0rd!Q", "token": "tok_123456abc"}')
    log.info("Authorization: Bearer abc.def.ghi-123456")
    log.info("snmp community=PubCommunity9")
    log.info("ket noi postgres://user:UrlPass77@host/db")
    log.info("chay snmpwalk -v3 -A AuthPassX1 -X PrivPassY2 host")
    log.info("tham so %s", {"secret": "ArgSecret66"})
    log.info("key=KeyValueQ77 api_key: ApiKeyZ88")
    try:
        raise RuntimeError("that bai voi password=ExcSecret55")
    except RuntimeError:
        log.exception("loi khi xu ly")


class TestLogging:
    def test_diem_chung_chuan_phuong_phap_log_thuong_se_lo(self):
        """Doi chung: logger THUONG (khong loc) lo bi mat -> bai kiem tra ben duoi co y nghia."""
        buf = io.StringIO()
        plain = logging.getLogger("lnm_test_plain")
        plain.handlers = [logging.StreamHandler(buf)]
        plain.propagate = False
        plain.setLevel(logging.INFO)
        _emit_samples(plain)
        text = buf.getvalue()
        assert sum(1 for s in SECRETS if s in text) >= 10

    def test_khong_bi_mat_nao_xuat_hien_trong_tep_log(self, tmp_path):
        log = L.setup_logging(str(tmp_path), "INFO", name="lnm_test_a")
        _emit_samples(log)
        L.shutdown_logging(log)
        text = (tmp_path / "lnm.log").read_text(encoding="utf-8")
        leaked = [s for s in SECRETS if s in text]
        assert leaked == [], "ro ri: %s" % leaked
        assert "***" in text
        assert "that bai voi" in text and "Traceback" in text   # van giu thong tin chan doan

    def test_khong_loc_qua_tay_cau_thuong(self, tmp_path):
        log = L.setup_logging(str(tmp_path), "INFO", name="lnm_test_b")
        log.info("quet 10.0.0.0/24 xong, 12 thiet bi, mac=aa:bb:cc:dd:ee:ff")
        L.shutdown_logging(log)
        text = (tmp_path / "lnm.log").read_text(encoding="utf-8")
        assert "quet 10.0.0.0/24 xong, 12 thiet bi, mac=aa:bb:cc:dd:ee:ff" in text

    def test_handler_ngoai_gan_them_van_khong_lo(self, tmp_path):
        log = L.setup_logging(str(tmp_path), "INFO", name="lnm_test_c")
        buf = io.StringIO()
        extra = logging.StreamHandler(buf)           # formatter thuong, khong phai cua LNM
        extra.addFilter(L.RedactingFilter())
        log.addHandler(extra)
        log.info("password=SuperSecret123")
        L.shutdown_logging(log)
        assert "SuperSecret123" not in buf.getvalue()

    def test_goi_lai_khong_nhan_doi_dong_log(self, tmp_path):
        L.setup_logging(str(tmp_path), "INFO", name="lnm_test_d")
        log = L.setup_logging(str(tmp_path), "INFO", name="lnm_test_d")
        log.info("mot dong")
        L.shutdown_logging(log)
        assert (tmp_path / "lnm.log").read_text(encoding="utf-8").count("mot dong") == 1

    def test_redact_mapping(self):
        out = L.redact_mapping({"a": 1, "password": "x", "n": [{"api_key": "y", "ok": 2}]})
        assert out == {"a": 1, "password": "***", "n": [{"api_key": "***", "ok": 2}]}


# ---------------------------------------------------------------- registry
def _cfg(modules, allow_network=False):
    return C.parse_config({"allow_network": allow_network, "modules": modules})


class TestRegistry:
    def _reg(self, cfg):
        calls = []
        r = ModuleRegistry(cfg, logging.getLogger("lnm_test_reg"))
        r.register(ModuleSpec("net", network_access=True, start=lambda c: calls.append("net")))
        r.register(ModuleSpec("local", network_access=False, start=lambda c: calls.append("local")))
        return r, calls

    def test_khong_cau_hinh_thi_tat_het_va_khong_goi_start(self):
        r, calls = self._reg(_cfg({}))
        assert set(r.start_all().values()) == {"DISABLED"}
        assert calls == []

    def test_module_mang_bat_nhung_allow_network_false_bi_chan(self):
        r, calls = self._reg(_cfg({"net": {"enabled": True}}, allow_network=False))
        st = r.start_all()
        assert st["net"] == "BLOCKED" and calls == []
        assert r.is_enabled("net") is False

    def test_allow_network_true_nhung_module_khong_bat_van_tat(self):
        r, calls = self._reg(_cfg({}, allow_network=True))
        assert r.start_all()["net"] == "DISABLED" and calls == []

    def test_hai_khoa_deu_mo_moi_chay(self):
        r, calls = self._reg(_cfg({"net": {"enabled": True}}, allow_network=True))
        assert r.start_all()["net"] == "RUNNING" and calls == ["net"]

    def test_module_noi_bo_chay_khi_bat(self):
        r, calls = self._reg(_cfg({"local": {"enabled": True}}))
        assert r.start_all()["local"] == "RUNNING" and calls == ["local"]

    def test_module_chua_khai_bao_luon_tat(self):
        r, calls = self._reg(_cfg({"ma": {"enabled": True}}, allow_network=True))
        r.start_all()
        assert "ma" not in r.status() and r.ignored == ["ma"]
        assert r.is_enabled("ma") is False and r.state("ma") == ModuleState.DISABLED

    def test_khai_bao_phai_ro_network_access(self):
        r = ModuleRegistry(_cfg({}))
        with pytest.raises(ModuleError):
            r.register(ModuleSpec("x", network_access=None))
        with pytest.raises(TypeError):
            ModuleSpec("x")   # khong co mac dinh cho network_access

    def test_khai_bao_trung_va_ten_sai(self):
        r = ModuleRegistry(_cfg({}))
        r.register(ModuleSpec("a", network_access=False))
        with pytest.raises(ModuleError):
            r.register(ModuleSpec("a", network_access=False))
        with pytest.raises(ModuleError):
            r.register(ModuleSpec("Bad Name", network_access=False))

    def test_mot_module_loi_khong_lam_hong_module_khac_va_log_khong_lo(self, tmp_path):
        log = L.setup_logging(str(tmp_path), "INFO", name="lnm_test_e")
        ran = []

        def boom(ctx):
            raise RuntimeError("hong password=InnerSecret99")

        r = ModuleRegistry(_cfg({"a": {"enabled": True}, "b": {"enabled": True}}), log)
        r.register(ModuleSpec("a", network_access=False, start=boom))
        r.register(ModuleSpec("b", network_access=False, start=lambda c: ran.append("b")))
        st = r.start_all()
        L.shutdown_logging(log)
        assert st == {"a": "FAILED", "b": "RUNNING"} and ran == ["b"]
        assert "InnerSecret99" not in (tmp_path / "lnm.log").read_text(encoding="utf-8")

    def test_stop_all_theo_thu_tu_nguoc(self):
        order = []
        r = ModuleRegistry(_cfg({"a": {"enabled": True}, "b": {"enabled": True}}))
        r.register(ModuleSpec("a", False, start=lambda c: None, stop=lambda c: order.append("a")))
        r.register(ModuleSpec("b", False, start=lambda c: None, stop=lambda c: order.append("b")))
        r.start_all()
        r.stop_all()
        assert order == ["b", "a"] and set(r.status().values()) == {"DISABLED"}


# ---------------------------------------------------------------- kho JSON
class TestJsonStore:
    def test_ghi_doc_co_dau(self, tmp_path):
        s = J.JsonStore(str(tmp_path))
        s.write("scan_history", {"ten": "Phong CNTT", "n": [1, 2]})
        assert s.read("scan_history") == {"ten": "Phong CNTT", "n": [1, 2]}
        assert s.read("khong_co", default=[]) == []

    def test_ghi_de_tao_ban_sao_luu_ban_cu(self, tmp_path):
        s = J.JsonStore(str(tmp_path))
        s.write("h", {"v": 1})
        assert s.list_backups("h") == []
        s.write("h", {"v": 2})
        b = s.list_backups("h")
        assert len(b) == 1 and json.load(open(b[0], encoding="utf-8")) == {"v": 1}
        assert s.read("h") == {"v": 2}

    def test_gioi_han_so_ban_sao_luu(self, tmp_path):
        s = J.JsonStore(str(tmp_path), backup_keep=2)
        for i in range(6):
            s.write("h", {"v": i})
        assert len(s.list_backups("h")) == 2
        assert [json.load(open(b, encoding="utf-8"))["v"] for b in s.list_backups("h")] == [3, 4]

    def test_ten_nguy_hiem_bi_tu_choi(self, tmp_path):
        s = J.JsonStore(str(tmp_path))
        for bad in ["../x", "a/b", "a\\b", "", ".an", "a.b", "x" * 100, None]:
            with pytest.raises(StorageError):
                s.write(bad, {})

    def test_khong_luu_truong_nhay_cam(self, tmp_path):
        s = J.JsonStore(str(tmp_path))
        with pytest.raises(StorageError) as e:
            s.write("h", {"devices": [{"ip": "10.0.0.1", "snmp_community": "PubCommunity9"}]})
        assert "PubCommunity9" not in str(e.value)
        assert not (tmp_path / "h.json").exists()

    # --- tinh huong ghi that bai: tep goc phai nguyen ven, khong de tep tam
    def _prepare(self, tmp_path):
        s = J.JsonStore(str(tmp_path))
        s.write("h", {"v": "goc"})
        return s

    def _assert_intact(self, tmp_path, s):
        assert s.read("h") == {"v": "goc"}
        assert [f for f in os.listdir(str(tmp_path)) if f.endswith(".tmp")] == []

    def test_that_bai_du_lieu_khong_tuan_tu_hoa_duoc(self, tmp_path):
        s = self._prepare(tmp_path)
        with pytest.raises(StorageError):
            s.write("h", {"v": object()})
        self._assert_intact(tmp_path, s)
        assert s.list_backups("h") == []

    def test_that_bai_khi_fsync(self, tmp_path, monkeypatch):
        s = self._prepare(tmp_path)

        def boom(fd):
            raise OSError(28, "disk day")
        monkeypatch.setattr(J.os, "fsync", boom)
        with pytest.raises(StorageError):
            s.write("h", {"v": "moi"})
        monkeypatch.undo()
        self._assert_intact(tmp_path, s)
        assert s.list_backups("h") == []

    def test_that_bai_khi_sao_luu(self, tmp_path, monkeypatch):
        s = self._prepare(tmp_path)

        def boom(*a, **k):
            raise OSError(13, "khong ghi duoc ban sao luu")
        monkeypatch.setattr(J.shutil, "copy2", boom)
        with pytest.raises(StorageError):
            s.write("h", {"v": "moi"})
        monkeypatch.undo()
        self._assert_intact(tmp_path, s)

    def test_that_bai_khi_os_replace(self, tmp_path, monkeypatch):
        s = self._prepare(tmp_path)

        def boom(a, b):
            raise OSError(5, "loi thay the")
        monkeypatch.setattr(J.os, "replace", boom)
        with pytest.raises(StorageError):
            s.write("h", {"v": "moi"})
        monkeypatch.undo()
        self._assert_intact(tmp_path, s)

    def test_tep_hong_bao_loi_va_khoi_phuc_tu_ban_sao_luu(self, tmp_path):
        s = J.JsonStore(str(tmp_path))
        s.write("h", {"v": 1})
        s.write("h", {"v": 2})                       # ban sao luu = {"v":1}
        (tmp_path / "h.json").write_text("{hong", encoding="utf-8")
        with pytest.raises(StorageError):
            s.read("h")
        used = s.restore_latest_backup("h")
        assert os.path.exists(used) and s.read("h") == {"v": 1}

    def test_khoi_phuc_bo_qua_ban_sao_luu_hong(self, tmp_path):
        s = J.JsonStore(str(tmp_path))
        s.write("h", {"v": 1})
        s.write("h", {"v": 2})
        s.write("h", {"v": 3})                       # sao luu: v1 (cu), v2 (moi)
        newest = s.list_backups("h")[-1]
        open(newest, "w").write("hong")
        (tmp_path / "h.json").write_text("{hong", encoding="utf-8")
        s.restore_latest_backup("h")
        assert s.read("h") == {"v": 1}

    def test_khong_co_ban_sao_luu_hop_le(self, tmp_path):
        s = J.JsonStore(str(tmp_path))
        with pytest.raises(StorageError):
            s.restore_latest_backup("h")

    def test_backup_keep_khong_hop_le(self, tmp_path):
        for bad in (0, -1, True, "3"):
            with pytest.raises(StorageError):
                J.JsonStore(str(tmp_path), backup_keep=bad)


# ---------------------------------------------------------------- doc lap, khong mang/db/credential
class TestIsolation:
    FORBIDDEN = ["ipc_v2", "import socket", "sqlite3", "subprocess", "urllib", "requests",
                 "http.client", "win32", "ctypes", "winreg", "import ssl", "paramiko", "pysnmp"]

    def _sources(self):
        out = []
        for d, _, fs in os.walk(os.path.join(ROOT, "lnm")):
            for f in fs:
                if f.endswith(".py"):
                    out.append(os.path.join(d, f))
        return out

    def test_co_ma_nguon_de_quet(self):
        assert len(self._sources()) >= 5

    def test_ma_nguon_b1_khong_dung_mang_database_credential_hay_ipc(self):
        for p in self._sources():
            text = open(p, encoding="utf-8").read()
            for token in self.FORBIDDEN:
                assert token not in text, "%s chua '%s'" % (p, token)

    def test_chi_dung_thu_vien_chuan(self):
        import ast
        std = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
        for p in self._sources():
            for node in ast.walk(ast.parse(open(p, encoding="utf-8").read())):
                mods = []
                if isinstance(node, ast.Import):
                    mods = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    mods = [node.module.split(".")[0]]
                for m in mods:
                    assert m == "lnm" or std is None or m in std, "%s import ngoai chuan: %s" % (p, m)
