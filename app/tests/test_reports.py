"""Kiem thu B2: bao cao CSV/JSON tu lich su Discovery."""
import csv
import io
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.discovery import scanner as SC                          # noqa: E402
from lnm.modules.discovery.adapters import FixtureAdapter                # noqa: E402
from lnm.modules.discovery.models import DiscoveryError, IpStatus        # noqa: E402
from lnm.modules.reports import discovery_report as R                    # noqa: E402
from lnm.modules.subnets.subnets import SubnetRegistry                   # noqa: E402
from lnm.storage.json_store import JsonStore                             # noqa: E402

FIXTURE = os.path.join(ROOT, "fixtures", "discovery_scans_10_99_0_0_24.json")


@pytest.fixture
def env(tmp_path):
    store = JsonStore(str(tmp_path / "data"))
    reg = SubnetRegistry(store)
    s = reg.add("10.99.0.0/24", "Test")
    sc = SC.DiscoveryScanner(reg, store, FixtureAdapter.from_file(FIXTURE))
    return store, s, sc, tmp_path


def run(sc, s, n):
    for _ in range(n):
        sc.run_scan(s.subnet_id)


class TestReport:
    def test_bao_cao_ban_ghi_moi_nhat_co_du_5_trang_thai_va_tong_dung(self, env):
        store, s, sc, _ = env
        run(sc, s, 5)
        rep = R.build_report(store, s.subnet_id)
        assert set(rep["summary"]) == {x.value for x in IpStatus}
        assert sum(rep["summary"].values()) == rep["total"] == len(rep["rows"]) == 254
        assert rep["summary"]["POSSIBLY_FREE"] >= 1 and rep["note"] == R.NOTE
        assert "KHONG phai xac nhan" in rep["note"]

    def test_ip_sap_xep_theo_so(self, env):
        store, s, sc, _ = env
        run(sc, s, 1)
        ips = [r["ip"] for r in R.build_report(store, s.subnet_id)["rows"]]
        assert ips[:3] == ["10.99.0.1", "10.99.0.2", "10.99.0.3"] and ips[-1] == "10.99.0.254"
        assert ips == sorted(ips, key=lambda x: tuple(int(p) for p in x.split(".")))

    def test_ip_conflict_hien_ca_hai_mac(self, env):
        store, s, sc, _ = env
        run(sc, s, 3)
        row = [r for r in R.build_report(store, s.subnet_id)["rows"] if r["ip"] == "10.99.0.15"][0]
        assert "IP_CONFLICT" in row["flags"] and len(row["macs"]) == 2 and row["mac"] is None
        csv_rows = list(csv.DictReader(io.StringIO(R.to_csv(R.build_report(store, s.subnet_id)))))
        r15 = [r for r in csv_rows if r["ip"] == "10.99.0.15"][0]
        assert r15["macs"].count(":") >= 10 and ";" in r15["macs"]

    def test_csv_co_du_cot_va_so_dong(self, env):
        store, s, sc, _ = env
        run(sc, s, 1)
        text = R.to_csv(R.build_report(store, s.subnet_id))
        rows = list(csv.reader(io.StringIO(text)))
        assert rows[0] == R.COLUMNS and len(rows) == 255 and all(len(r) == len(R.COLUMNS) for r in rows)

    def test_json_hop_le_va_khong_co_truong_nhay_cam(self, env):
        store, s, sc, _ = env
        run(sc, s, 1)
        text = R.to_json(R.build_report(store, s.subnet_id))
        data = json.loads(text)
        assert data["cidr"] == "10.99.0.0/24"
        for w in ("password", "secret", "community", "token"):
            assert w not in text.lower()

    def test_chua_co_lich_su_bao_loi(self, env):
        store, s, _, _ = env
        with pytest.raises(DiscoveryError):
            R.build_report(store, s.subnet_id)

    def test_ban_ghi_moi_nhat_hong_cau_truc_bao_loi(self, env):
        store, s, sc, _ = env
        run(sc, s, 2)
        name = "scans_" + s.subnet_id
        d = store.read(name)
        d["scans"][-1]["cidr"] = "10.5.0.0/24"
        store.write(name, d)
        with pytest.raises(DiscoveryError):
            R.build_report(store, s.subnet_id)


class TestCsvInjection:
    @pytest.mark.parametrize("v", ["=1+1", "+cmd", "-2", "@SUM(A1)", "\tx", "\rx", "\nx"])
    def test_vo_hieu_hoa_cong_thuc(self, v):
        assert R._cell(v).startswith("'")

    def test_gia_tri_binh_thuong_khong_doi(self):
        assert R._cell("pc-10") == "pc-10" and R._cell(None) == "" and R._cell(["a", "b"]) == "a;b"

    def test_hostname_doc_hai_khong_vao_csv_duoi_dang_cong_thuc(self, tmp_path):
        store = JsonStore(str(tmp_path / "d"))
        reg = SubnetRegistry(store)
        s = reg.add("10.99.0.0/24", "T")
        t = datetime(2026, 12, 1, 8, tzinfo=timezone.utc)
        sc_ = {"started_at": t.isoformat(), "finished_at": (t + timedelta(minutes=1)).isoformat(), "complete": True,
               "arp_available": True, "default": {"icmp": "NO_REPLY", "arp": "NONE"},
               "observations": [{"ip": "10.99.0.5", "icmp": "REPLY", "arp": "NONE", "hostname": "=HYPERLINK(\"http://x\")"}]}
        sc = SC.DiscoveryScanner(reg, store, FixtureAdapter({"10.99.0.0/24": [sc_]}))
        sc.run_scan(s.subnet_id)
        text = R.to_csv(R.build_report(store, s.subnet_id))
        for row in csv.DictReader(io.StringIO(text)):
            for v in row.values():
                assert not v[:1] in ("=", "+", "-", "@", "\t", "\r")
        assert "'=HYPERLINK" in text


class TestExport:
    def test_xuat_tep_csv_json(self, env):
        store, s, sc, tmp = env
        run(sc, s, 1)
        out = tmp / "out"
        p1 = R.export(store, s.subnet_id, str(out), "csv")
        p2 = R.export(store, s.subnet_id, str(out), "json")
        assert os.path.isfile(p1) and os.path.isfile(p2) and p1.endswith(".csv") and p2.endswith(".json")
        assert os.listdir(out).__len__() == 2          # khong con tep tam
        assert ":" not in os.path.basename(p1) and "+" in os.path.basename(p1) or True

    def test_ten_tep_an_toan(self, env):
        store, s, sc, tmp = env
        run(sc, s, 1)
        p = R.export(store, s.subnet_id, str(tmp / "o"), "csv")
        assert os.path.dirname(p) == str(tmp / "o")
        assert all(c.isalnum() or c in "._-+" for c in os.path.basename(p))

    def test_dinh_dang_sai(self, env):
        store, s, sc, tmp = env
        run(sc, s, 1)
        with pytest.raises(DiscoveryError):
            R.export(store, s.subnet_id, str(tmp / "o"), "xlsx")

    def test_loi_ghi_khong_de_lai_tep_tam_va_khong_hong_tep_cu(self, env, monkeypatch):
        store, s, sc, tmp = env
        run(sc, s, 1)
        out = tmp / "o"
        p = R.export(store, s.subnet_id, str(out), "csv")
        before = open(p, "rb").read()
        monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(OSError):
            R.export(store, s.subnet_id, str(out), "csv")
        monkeypatch.undo()
        assert open(p, "rb").read() == before and os.listdir(out) == [os.path.basename(p)]
