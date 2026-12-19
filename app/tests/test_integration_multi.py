"""Kiem thu B4 (hoan thien): GHIM nguon theo lan chay + tich hop NHIEU SUBNET dung chung switch."""
import copy
import csv
import io
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.core import config as C                                          # noqa: E402
from lnm.core.errors import StorageError                                  # noqa: E402
from lnm.modules.discovery.adapters import FixtureAdapter, ProbeAdapter   # noqa: E402
from lnm.modules.discovery.scanner import DiscoveryScanner                # noqa: E402
from lnm.modules.integration import orchestrator as ORC                   # noqa: E402
from lnm.modules.integration import summaries as SM                       # noqa: E402
from lnm.modules.integration.models import IntegrationError, IntegrationParams, multi_overall_from   # noqa: E402
from lnm.modules.integration.orchestrator import IntegratedService, PinnedStore   # noqa: E402
from lnm.modules.linkspeed.adapters import FixtureSpeedAdapter            # noqa: E402
from lnm.modules.linkspeed.service import LinkSpeedService                # noqa: E402
from lnm.modules.reports import discovery_report as DR                    # noqa: E402
from lnm.modules.reports import integrated_report as IR                   # noqa: E402
from lnm.modules.subnets.subnets import SubnetRegistry                    # noqa: E402
from lnm.modules.topology.adapters import FixtureTopologyAdapter, TopologyAdapter, parse_source   # noqa: E402
from lnm.storage.json_store import JsonStore                              # noqa: E402

TZ = timezone(timedelta(hours=7))
NOW = datetime(2026, 12, 12, 13, 40, tzinfo=TZ)
DISC = os.path.join(ROOT, "fixtures", "discovery_scans_10_99_0_0_24.json")
LS = os.path.join(ROOT, "fixtures", "linkspeed_10_99_0_0_24.json")
TP = os.path.join(ROOT, "fixtures", "topology_10_99_0_0_24.json")
ALL_MODS = ("discovery", "linkspeed", "topology", "integration")
MAC0A = "02:00:00:00:00:0a"


def cfg(mods=ALL_MODS):
    return C.parse_config({"modules": {k: {"enabled": True} for k in mods}})


def disc_data(octet, drop_mac=False):
    d = json.loads(open(DISC).read().replace("10.99.0.", "10.99.%d." % octet))
    if drop_mac:
        for sc in d["scans"]:
            for o in sc.get("observations", []):
                o.pop("mac", None)
            if isinstance(sc.get("default"), dict):
                sc["default"].pop("mac", None)
    return d


def sid_of(octet):
    return "10_99_%d_0_24" % octet


class DiscRouter(ProbeAdapter):
    """Chuyen tiep theo CIDR den adapter fixture; subnet trong `failing` nem loi."""
    name = "fixture_router"
    requires_network = False

    def __init__(self, inner, failing=()):
        self._inner, self._failing = inner, set(failing)

    def scan(self, subnet, ips, params):
        if subnet.cidr in self._failing:
            raise RuntimeError("loi gia lap")
        return self._inner.scan(subnet, ips, params)


class TwoFaceTopology(TopologyAdapter):
    """Lan doc thu hai tra ve du lieu khac (mo phong nguon thay doi giua cac lan doc)."""
    name = "two_face"
    requires_network = False

    def __init__(self, first, second):
        self._d, self._n = [first, second], 0

    def read(self):
        d = self._d[min(self._n, 1)]
        self._n += 1
        return parse_source(copy.deepcopy(d), self.name, False)


def mk(tmp, octets=(0, 1), drop_mac_for=(), failing=(), tp=None, ls_data=None, config=None):
    store = JsonStore(str(tmp / "d"))
    reg = SubnetRegistry(store)
    scans = {}
    for o in octets:
        d = disc_data(o, drop_mac=o in drop_mac_for)
        scans[d["cidr"]] = d["scans"]
        reg.add(d["cidr"], "S%d" % o)
    disc = DiscRouter(FixtureAdapter(scans), failing)
    ls = FixtureSpeedAdapter(ls_data) if ls_data is not None else FixtureSpeedAdapter.from_file(LS)
    sv = IntegratedService(config or cfg(), reg, store, disc, ls, tp or FixtureTopologyAdapter.from_file(TP))
    return store, reg, [sid_of(o) for o in octets], sv


@pytest.fixture
def two(tmp_path):
    store, reg, sids, sv = mk(tmp_path)
    return store, reg, sids, sv, sv.run_multi(sids, NOW)


# ===================================================================== 1. GHIM nguon theo lan chay
class TestPinnedStore:
    def _store(self, tmp_path):
        st = JsonStore(str(tmp_path))
        st.write("scans_x", {"scans": [{"scan_id": "a"}, {"scan_id": "b"}, {"scan_id": "c"}]})
        st.write("linkspeed_x", {"snapshots": [{"snapshot_id": "l1"}, {"snapshot_id": "l2"}]})
        st.write("other", {"v": 1})
        return st

    def pins(self, d, l):
        return {"scans_x": ("scans", "scan_id", d), "linkspeed_x": ("snapshots", "snapshot_id", l)}

    def test_cat_den_ban_ghi_ghim_va_an_ban_ghi_moi_hon(self, tmp_path):
        st = self._store(tmp_path)
        v = PinnedStore(st, self.pins("b", "l1"))
        assert [x["scan_id"] for x in v.read("scans_x")["scans"]] == ["a", "b"]
        assert [x["snapshot_id"] for x in v.read("linkspeed_x")["snapshots"]] == ["l1"]
        assert [x["scan_id"] for x in st.read("scans_x")["scans"]] == ["a", "b", "c"]          # kho that khong doi

    def test_nguon_khong_thuoc_lan_chay_bi_an_hoan_toan(self, tmp_path):
        v = PinnedStore(self._store(tmp_path), self.pins(None, None))
        assert v.read("scans_x") is None and v.read("linkspeed_x") is None and v.read("linkspeed_x", default="D") == "D"

    def test_id_ghim_khong_ton_tai_bi_an_va_has_pinned_sai(self, tmp_path):
        v = PinnedStore(self._store(tmp_path), self.pins("zzz", "l2"))
        assert v.read("scans_x") is None and v.has_pinned("scans_x") is False and v.has_pinned("linkspeed_x") is True

    def test_kho_khac_va_ghi_chuyen_thang(self, tmp_path):
        st = self._store(tmp_path)
        v = PinnedStore(st, self.pins("a", "l1"))
        assert v.read("other") == {"v": 1}
        v.write("topology_x", {"k": 2})
        assert st.read("topology_x") == {"k": 2} and v.read("topology_x") == {"k": 2}

    def test_cau_truc_hong_tra_nguyen_de_nguoi_dung_bao_loi(self, tmp_path):
        st = JsonStore(str(tmp_path))
        st.write("scans_x", {"scans": "x"})
        assert PinnedStore(st, {"scans_x": ("scans", "scan_id", "a")}).read("scans_x") == {"scans": "x"}


class TestPinning:
    def test_topology_dung_dung_nguon_cua_lan_chay_va_luu_id(self, tmp_path):
        store, _, sids, sv = mk(tmp_path, octets=(0,))
        sid = sids[0]
        snap = sv.run(sid, NOW)
        si = snap["source_ids"]
        assert si["pinned"] is True and si["discovery_scan_id"] == snap["discovery_result"]["scan_id"]
        assert si["linkspeed_snapshot_id"] == snap["linkspeed_result"]["snapshot_id"]
        assert si["topology_snapshot_id"] == snap["topology_result"]["snapshot_id"]
        assert si["topology_inputs"] == {"discovery_scan_id": si["discovery_scan_id"], "linkspeed_snapshot_id": si["linkspeed_snapshot_id"]}
        assert snap["topology_result"]["discovery_scan_id"] == si["discovery_scan_id"]

    def _newer_writer(self, monkeypatch, store, reg, sid):
        """Mo phong nguoi ghi khac: ngay sau khi Link Speed cua lan chay nay xong, ghi them quet Discovery va Link Speed MOI HON."""
        orig = LinkSpeedService.run
        state = {}

        def wrap(self, subnet_id, now):
            rec = orig(self, subnet_id, now)
            sc = DiscoveryScanner(reg, store, FixtureAdapter.from_file(DISC))
            sc._adapter._cursor[reg.get(sid).cidr] = 3                    # quet thu 4 trong kich ban -> ban ghi khac, moi hon
            state["new_scan"] = sc.run_scan(sid)["scan_id"]
            state["new_ls"] = orig(LinkSpeedService(reg, store, FixtureSpeedAdapter.from_file(LS)), sid, now + timedelta(minutes=30))["snapshot_id"]
            return rec
        monkeypatch.setattr(LinkSpeedService, "run", wrap)
        return state

    def test_co_du_lieu_moi_hon_trong_kho_topology_khong_lay_nham(self, tmp_path, monkeypatch):
        store, reg, sids, sv = mk(tmp_path, octets=(0,))
        sid = sids[0]
        state = self._newer_writer(monkeypatch, store, reg, sid)
        snap = sv.run(sid, NOW)
        d_id, l_id = snap["discovery_result"]["scan_id"], snap["linkspeed_result"]["snapshot_id"]
        assert state["new_scan"] != d_id and state["new_ls"] != l_id                       # du lieu moi hon THAT SU nam trong kho
        assert store.read("scans_" + sid)["scans"][-1]["scan_id"] == state["new_scan"]
        assert store.read("linkspeed_" + sid)["snapshots"][-1]["snapshot_id"] == state["new_ls"]
        tp = snap["topology_result"]
        assert tp["discovery_scan_id"] == d_id and tp["linkspeed_snapshot_id"] == l_id     # van dung nguon cua lan chay nay
        assert snap["module_status"]["topology"]["status"] == "SUCCESS" and snap["overall_status"] == "COMPLETE"
        IR.build_report(store, sid, NOW)

    def test_neu_ghim_that_bai_phat_hien_pin_violation_khong_chap_nhan_im_lang(self, tmp_path, monkeypatch):
        class NoPin:                                                         # mo phong lop ghim hong: chuyen thang xuong kho that
            def __init__(self, real, pins):
                self._r = real

            def has_pinned(self, name):
                return True

            def read(self, name, default=None):
                return self._r.read(name, default)

            def write(self, name, data):
                return self._r.write(name, data)
        store, reg, sids, sv = mk(tmp_path, octets=(0,))
        sid = sids[0]
        self._newer_writer(monkeypatch, store, reg, sid)
        monkeypatch.setattr(ORC, "PinnedStore", NoPin)
        snap = sv.run(sid, NOW)
        assert snap["module_status"]["topology"]["status"] == "FAILED" and snap["topology_result"] is None
        assert snap["errors"][-1]["step"] == "topology" and "PIN_VIOLATION" in snap["errors"][-1]["message"]
        assert snap["overall_status"] == "PARTIAL"
        assert snap["source_ids"]["topology_snapshot_id"] is None
        IR.build_report(store, sid, NOW)

    def test_khong_tim_thay_ban_ghi_ghim_la_failed_co_ly_do(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PinnedStore, "has_pinned", lambda self, name: False)
        store, _, sids, sv = mk(tmp_path, octets=(0,))
        snap = sv.run(sids[0], NOW)
        assert snap["module_status"]["topology"]["status"] == "FAILED" and "PIN_SOURCE_NOT_FOUND" in snap["errors"][-1]["message"]
        assert store.read("topology_" + sids[0]) is None                     # khong chay Topology khi khong ghim duoc

    def test_thieu_nguon_khong_am_tham_dung_du_lieu_cu(self, tmp_path):
        store, reg, sids, sv = mk(tmp_path, octets=(0,))
        sid = sids[0]
        sv.run(sid, NOW)
        sv2 = IntegratedService(cfg(), reg, store, FailD(), FixtureSpeedAdapter.from_file(LS), FixtureTopologyAdapter.from_file(TP))
        snap = sv2.run(sid, NOW + timedelta(minutes=5))
        tp = snap["topology_result"]
        assert tp["discovery_scan_id"] is None and tp["linkspeed_snapshot_id"] is None and tp["unobserved_endpoints"] == []
        assert snap["module_status"]["topology"]["status"] == "PARTIAL"
        # chi Link Speed thieu (Discovery co): khong dung Link Speed cu
        da = FixtureAdapter.from_file(DISC)
        da._cursor[reg.get(sid).cidr] = 1                                    # quet tiep theo trong kich ban (thoi gian lon hon)
        sv3 = IntegratedService(cfg(), reg, store, da, FailL(), FixtureTopologyAdapter.from_file(TP))
        snap3 = sv3.run(sid, NOW + timedelta(minutes=10))
        assert snap3["topology_result"]["linkspeed_snapshot_id"] is None
        assert snap3["topology_result"]["discovery_scan_id"] == snap3["discovery_result"]["scan_id"]
        assert snap3["module_status"]["topology"]["reason"] == "LINKSPEED_NOT_AVAILABLE_FOR_THIS_RUN"

    def test_module_nguon_tat_cung_khong_dung_du_lieu_cu(self, tmp_path):
        store, reg, sids, sv = mk(tmp_path, octets=(0,))
        sid = sids[0]
        sv.run(sid, NOW)
        sv2 = IntegratedService(cfg(("discovery", "topology", "integration")), reg, store, FixtureAdapter.from_file(DISC),
                                FixtureSpeedAdapter.from_file(LS), FixtureTopologyAdapter.from_file(TP))
        snap = sv2.run(sid, NOW + timedelta(minutes=5))
        assert snap["topology_result"]["linkspeed_snapshot_id"] is None
        assert snap["module_status"]["topology"]["status"] == "PARTIAL"

    def test_validate_phat_hien_ghim_bi_pha(self, tmp_path):
        store, _, sids, sv = mk(tmp_path, octets=(0,))
        sid = sids[0]
        sv.run(sid, NOW)
        for mut in (lambda s: s["source_ids"]["topology_inputs"].update(discovery_scan_id="khac"),
                    lambda s: s["source_ids"].update(discovery_scan_id="khac"),
                    lambda s: s["source_ids"].update(pinned=False),
                    lambda s: s.pop("source_ids"),
                    lambda s: s["topology_result"].update(linkspeed_snapshot_id="ls-cu"),
                    lambda s: s["topology_result"].update(discovery_scan_id=None)):
            d = store.read("integrated_" + sid)
            orig = copy.deepcopy(d)
            mut(d["snapshots"][-1])
            store.write("integrated_" + sid, d)
            with pytest.raises(IntegrationError):
                IR.build_report(store, sid, NOW)
            store.write("integrated_" + sid, orig)
            IR.build_report(store, sid, NOW)

    def test_schema_cu_1_0_van_doc_duoc(self, tmp_path):
        store, _, sids, sv = mk(tmp_path, octets=(0,))
        sid = sids[0]
        sv.run(sid, NOW)
        d = store.read("integrated_" + sid)
        d["snapshots"][-1]["schema_version"] = "1.0"
        d["snapshots"][-1].pop("source_ids")
        store.write("integrated_" + sid, d)
        assert IR.build_report(store, sid, NOW)["schema_version"] == "1.0"


class FailD(ProbeAdapter):
    name = "fail_d"
    requires_network = False

    def scan(self, subnet, ips, params):
        raise RuntimeError("x")


class FailL(FixtureSpeedAdapter.__mro__[1]):
    name = "fail_l"
    requires_network = False

    def read(self):
        raise RuntimeError("x")


# ===================================================================== 2. NHIEU SUBNET
class TestMultiSubnet:
    def test_chay_hai_subnet_complete_moi_subnet_co_snapshot_rieng(self, two):
        store, _, sids, sv, m = two
        assert m["overall_status"] == "COMPLETE" and m["kind"] == "MULTI_SUBNET"
        assert [e["subnet_id"] for e in m["subnet_results"]] == sids and all(e["run_status"] == "RUN" for e in m["subnet_results"])
        for e in m["subnet_results"]:
            sub = sv.get_snapshot(e["subnet_id"], e["snapshot_id"])
            assert sub["overall_status"] == "COMPLETE" and sub["source_ids"] == e["source_ids"]
        assert m["subnet_scope"]["requested_subnet_ids"] == sids
        assert m["summary"]["subnets_requested"] == 2 and m["summary"]["subnets_run"] == 2

    def test_switch_lien_quan_nhieu_subnet(self, two):
        m = two[4]
        assert m["switch_subnets"]["sw-mau-1"] == ["10_99_0_0_24", "10_99_1_0_24"]
        assert m["subnet_switches"]["10_99_1_0_24"] == sorted(m["subnet_switches"]["10_99_1_0_24"]) and "sw-mau-1" in m["subnet_switches"]["10_99_1_0_24"]
        assert m["summary"]["switches_related_to_multiple_subnets"] >= 2
        tsw = {s["switch_id"]: s for s in m["subnet_scope"]["topology_scope"]["switches"]}
        assert tsw["sw-mau-1"]["subnets_with_placed_devices"] == ["10_99_0_0_24", "10_99_1_0_24"]

    def test_thiet_bi_nhieu_subnet_chi_mot_danh_tinh(self, two):
        m = two[4]
        keys = [d["device_ref"] for d in m["global_devices"]]
        assert len(keys) == len(set(keys))
        d = [x for x in m["global_devices"] if x["device_ref"] == "mac:" + MAC0A]
        assert len(d) == 1 and d[0]["subnets"] == ["10_99_0_0_24", "10_99_1_0_24"] and len(d[0]["memberships"]) == 2
        assert {x["ip"] for x in d[0]["memberships"]} == {"10.99.0.10", "10.99.1.10"}
        assert "MAC_IN_MULTIPLE_SUBNETS" in d[0]["flags"] and d[0]["identity_kind"] == "MAC"
        assert d[0]["topology"]["placement"] == "ATTACHED" and d[0]["topology"]["switch_id"] == "sw-mau-1" and d[0]["topology"]["port"] == "Gi1/0/1"
        assert [x for x in m["global_devices"] if x.get("mac")].count(d[0]) == 1
        macs = [x["mac"] for x in m["global_devices"] if x.get("mac")]
        assert len(macs) == len(set(macs))

    def test_khong_mat_du_lieu_rieng_cua_tung_subnet(self, two):
        store, _, sids, sv, m = two
        total = 0
        for sid in sids:
            sub = [sv.get_snapshot(sid, e["snapshot_id"]) for e in m["subnet_results"] if e["subnet_id"] == sid][0]
            assert sub["discovery_result"]["rows"] == DR.build_report(store, sid)["rows"]
            assert all(r["ip"].startswith("10.99.%s." % sid.split("_")[2]) for r in sub["discovery_result"]["rows"])
            total += len(sub["unified_devices"])
        per_membership = sum(len(d["memberships"]) for d in m["global_devices"]) + sum(len(i["memberships"]) for i in m["infrastructure_devices"])
        assert per_membership == total == 12
        assert m["summary"]["device_memberships"] == sum(len(d["memberships"]) for d in m["global_devices"])

    def test_quan_he_nhieu_nhieu_thiet_bi_subnet_switch_port(self, two):
        m = two[4]
        rel = [r for r in m["relations"] if r["device_ref"] == "mac:" + MAC0A]
        assert len(rel) == 2 and {r["subnet_id"] for r in rel} == {"10_99_0_0_24", "10_99_1_0_24"}
        assert {(r["switch_id"], r["port"]) for r in rel} == {("sw-mau-1", "Gi1/0/1")}
        assert {r["ip"] for r in rel} == {"10.99.0.10", "10.99.1.10"}
        sw1 = [r for r in m["relations"] if r["switch_id"] == "sw-mau-1" and r["placement"] == "ATTACHED"]
        assert len({r["subnet_id"] for r in sw1}) == 2 and len({r["device_ref"] for r in sw1}) == 2

    def test_pham_vi_quet_khac_pham_vi_topology_lien_quan(self, tmp_path):
        store, _, sids, sv = mk(tmp_path, octets=(0, 1, 2), drop_mac_for=(2,))
        m = sv.run_multi(sids, NOW)
        sc = m["subnet_scope"]
        assert [x["subnet_id"] for x in sc["scanned_subnets"]] == sids
        assert sc["topology_scope"]["scanned_subnets_without_topology_relation"] == ["10_99_2_0_24"]
        assert "10_99_2_0_24" not in m["subnet_switches"] and "10_99_2_0_24" not in {s for v in m["switch_subnets"].values() for s in v}
        sub2 = sv.get_snapshot("10_99_2_0_24")
        assert sub2["discovery_result"]["rows"] and sub2["module_status"]["discovery"]["status"] in ("SUCCESS", "PARTIAL")   # du lieu Discovery rieng con nguyen
        IR.build_multi_report(store, NOW)

    def test_ip_khong_mac_khong_bi_gop_theo_ten_hay_ip(self, two):
        m = two[4]
        ipo = [d for d in m["global_devices"] if d["identity_kind"] == "IP_ONLY"]
        assert sorted(d["device_ref"] for d in ipo) == ["ip:10_99_0_0_24:10.99.0.13", "ip:10_99_1_0_24:10.99.1.13"]
        assert all("NO_MAC" in d["flags"] and d["subnets"] and len(d["subnets"]) == 1 and d["topology"] is None for d in ipo)
        assert all(d["hostnames"] == ["printer-13"] for d in ipo)             # trung hostname van KHONG gop

    def test_thiet_bi_ha_tang_la_danh_tinh_rieng(self, two):
        m = two[4]
        inv = {i["device_id"]: i for i in m["infrastructure_devices"]}
        assert set(inv) == {"router-1", "sw-core", "sw-mau-1", "sw-mau-2"}
        assert not [d for d in m["global_devices"] if d["mac"] in {c for i in inv.values() for c in i["chassis_macs"]}]

    def test_ket_qua_topology_dung_chung_khong_nhan_doi(self, two):
        m = two[4]
        sh = m["shared_topology"]
        assert sh is not None and set(sh["source_topology_snapshots"]) == {"10_99_0_0_24", "10_99_1_0_24"}
        assert {n["node_id"] for n in sh["nodes"] if n["kind"] == "SWITCH"} == {"sw-core", "sw-mau-1", "sw-mau-2"}
        assert len(sh["ports"]) == 15 and len(sh["port_groups"]) == 1                   # moi cong/nhom chi mot lan, khong x2
        assert not [n for n in sh["nodes"] if n["kind"] == "ENDPOINT"]

    def test_nhom_his_va_loop_trong_nhieu_subnet(self, two):
        m = two[4]
        assert len(m["shared_topology"]["port_groups"]) == 1 and m["shared_topology"]["port_groups"][0]["lag_confirmed_by_switch"] is False
        assert m["loop_assessment"]["state"] == "NOT_EVALUATED"
        text = json.dumps(m)
        assert "LOOP_CONFIRMED" not in text and "LOOP_CANDIDATE" not in text

    def test_nguon_ghim_theo_tung_subnet(self, two):
        store, _, sids, sv, m = two
        ids = set()
        for e in m["subnet_results"]:
            si = e["source_ids"]
            assert si["topology_inputs"]["discovery_scan_id"] == si["discovery_scan_id"] and si["discovery_scan_id"].startswith(e["subnet_id"])
            assert si["linkspeed_snapshot_id"].startswith("ls-" + e["subnet_id"]) and si["topology_snapshot_id"].startswith("tp-" + e["subnet_id"])
            ids.add(si["discovery_scan_id"])
        assert len(ids) == 2

    # ----------------------------- loi cua mot subnet khong lam mat subnet khac
    def test_subnet_khong_ton_tai_bi_tu_choi_subnet_khac_giu_nguyen(self, tmp_path):
        store, _, sids, sv = mk(tmp_path)
        m = sv.run_multi([sids[0], "khong-co", sids[1]], NOW)
        st = {e["subnet_id"]: e["run_status"] for e in m["subnet_results"]}
        assert st == {sids[0]: "RUN", "khong-co": "REJECTED", sids[1]: "RUN"} and m["overall_status"] == "PARTIAL"
        assert [e for e in m["errors"] if e["step"] == "subnet:khong-co"] and m["summary"]["subnets_rejected_or_not_saved"] == 1
        assert len(m["global_devices"]) > 0 and any(len(d["subnets"]) == 2 for d in m["global_devices"])
        IR.build_multi_report(store, NOW)

    def test_lich_su_hong_mot_subnet_chi_tu_choi_subnet_do(self, tmp_path):
        store, _, sids, sv = mk(tmp_path)
        (tmp_path / "d" / ("integrated_%s.json" % sids[1])).write_text("{hong", encoding="utf-8")
        m = sv.run_multi(sids, NOW)
        assert [e["run_status"] for e in m["subnet_results"]] == ["RUN", "REJECTED"] and m["overall_status"] == "PARTIAL"
        assert store.read("scans_" + sids[1]) is None                           # subnet bi tu choi khong chay buoc nao
        assert all(len(d["subnets"]) == 1 for d in m["global_devices"])
        IR.build_multi_report(store, NOW)

    def test_thoi_diem_khong_tang_o_mot_subnet_chi_tu_choi_subnet_do(self, tmp_path):
        store, _, sids, sv = mk(tmp_path)
        sv.run(sids[1], NOW + timedelta(minutes=30))
        m = sv.run_multi(sids, NOW)
        assert [e["run_status"] for e in m["subnet_results"]] == ["RUN", "REJECTED"] and m["subnet_results"][1]["reason"] == "IntegrationError"

    def test_loi_discovery_o_mot_subnet(self, tmp_path):
        store, _, sids, sv = mk(tmp_path, failing=("10.99.1.0/24",))
        m = sv.run_multi(sids, NOW)
        by = {e["subnet_id"]: e for e in m["subnet_results"]}
        assert by[sids[0]]["overall_status"] == "COMPLETE" and by[sids[1]]["overall_status"] == "PARTIAL"
        assert by[sids[1]]["module_status"] == {"configuration": "SUCCESS", "discovery": "FAILED", "linkspeed": "SKIPPED", "topology": "PARTIAL"}
        assert m["overall_status"] == "PARTIAL"
        d = [x for x in m["global_devices"] if x["device_ref"] == "mac:" + MAC0A][0]
        assert d["subnets"] == [sids[0]] and "MAC_IN_MULTIPLE_SUBNETS" not in d["flags"]        # khong suy luan thanh vien subnet loi
        assert [r for r in m["relations"] if r["subnet_id"] == sids[1]] == []
        IR.build_multi_report(store, NOW)

    def test_tat_ca_subnet_bi_tu_choi_la_failed_va_van_ghi(self, tmp_path):
        store, _, sids, sv = mk(tmp_path)
        m = sv.run_multi(["x1", "x2"], NOW)
        assert m["overall_status"] == "FAILED" and m["global_devices"] == [] and m["relations"] == []
        assert IR.build_multi_report(store, NOW)["overall_status"] == "FAILED"

    # ----------------------------- thieu / mau thuan giu nguyen trang thai
    def test_cau_truc_nguon_thay_doi_giua_cac_lan_doc_khong_chon_ben_nao(self, tmp_path):
        base = json.load(open(TP))
        alt = copy.deepcopy(base)
        alt["switches"][0]["lldp"]["neighbors"] = [n for n in alt["switches"][0]["lldp"]["neighbors"] if n["local_ifindex"] != 3]  # bo LLDP cong GE3
        store, _, sids, sv = mk(tmp_path, tp=TwoFaceTopology(base, alt))
        m = sv.run_multi(sids, NOW)
        assert m["shared_topology"] is None and m["overall_status"] == "PARTIAL"
        assert any(w["code"] == "TOPOLOGY_STRUCTURE_DIFFERS_BETWEEN_SUBNET_RUNS" for w in m["warnings"])
        by = {e["subnet_id"]: e for e in m["subnet_results"]}
        assert all(e["overall_status"] == "COMPLETE" for e in by.values())            # tung subnet van giu nguyen ket qua cua minh
        assert sv.get_snapshot(sids[0])["topology_result"]["links"] != sv.get_snapshot(sids[1])["topology_result"]["links"]
        IR.build_multi_report(store, NOW)

    def test_giu_trang_thai_unknown_cua_tung_subnet(self, two):
        m = two[4]
        for d in m["global_devices"]:
            for ms in d["memberships"]:
                if ms["link_speed"] and ms["link_speed"]["speed_mbps"] is None:
                    assert ms["link_speed"]["group"] == "UNKNOWN" and ms["link_speed"]["unknown_reason"]
        d14 = [x for x in m["global_devices"] if x["device_ref"] == "mac:02:00:00:00:00:0e"][0]
        assert d14["topology"]["placement"] == "UNPLACED_SEEN_ONLY_BEHIND_LINK" and d14["topology"]["status"] == "UNKNOWN"
        assert not [r for r in m["relations"] if r["device_ref"] == d14["device_ref"] and r["placement"] in SM.PLACED]

    def test_chay_hai_lan_lich_su_va_doc_lai(self, tmp_path):
        store, _, sids, sv = mk(tmp_path)
        a = sv.run_multi(sids, NOW)
        b = sv.run_multi(sids, NOW + timedelta(minutes=5))
        assert [x["snapshot_id"] for x in sv.list_multi_snapshots()] == [a["snapshot_id"], b["snapshot_id"]]
        assert sv.get_multi_snapshot()["snapshot_id"] == b["snapshot_id"] and sv.get_multi_snapshot(a["snapshot_id"]) == a
        with pytest.raises(IntegrationError):
            sv.get_multi_snapshot("intm-khong-co")
        with pytest.raises(IntegrationError):
            sv.run_multi(sids, NOW + timedelta(minutes=5))
        assert len(sv.list_snapshots(sids[0])) == 2

    def test_dau_vao_va_lich_su_multi(self, tmp_path):
        store, _, sids, sv = mk(tmp_path)
        for bad in ([], (), "x", None, ["a", "a"], [1], [""]):
            with pytest.raises(IntegrationError):
                sv.run_multi(bad, NOW)
        with pytest.raises(IntegrationError):
            sv.run_multi(sids, datetime(2026, 12, 12, 13, 40))
        path = tmp_path / "d" / "integrated_multi.json"
        path.write_text("{hong", encoding="utf-8")
        with pytest.raises(IntegrationError):
            sv.run_multi(sids, NOW)
        assert store.read("scans_" + sids[0]) is None                           # lich su multi hong -> chua chay gi

    def test_chan_adapter_mang_va_cau_hinh(self, tmp_path):
        class Net(FailD):
            name = "net"
            requires_network = True
        store = JsonStore(str(tmp_path / "d"))
        reg = SubnetRegistry(store)
        s = reg.add("10.99.0.0/24", "x")
        sv = IntegratedService(cfg(), reg, store, Net(), FixtureSpeedAdapter.from_file(LS), FixtureTopologyAdapter.from_file(TP))
        with pytest.raises(Exception):
            sv.run_multi([s.subnet_id], NOW)
        assert store.read("scans_" + s.subnet_id) is None
        sv2 = IntegratedService(cfg(("discovery", "linkspeed", "topology")), reg, store, FailD(), FixtureSpeedAdapter.from_file(LS),
                                FixtureTopologyAdapter.from_file(TP))
        with pytest.raises(IntegrationError):
            sv2.run_multi([s.subnet_id], NOW)

    def test_ghi_that_bai_snapshot_subnet(self, tmp_path, monkeypatch):
        store, _, sids, sv = mk(tmp_path)
        real = store.write

        def w(name, data):
            if name == "integrated_" + sids[1]:
                raise StorageError("dia day")
            return real(name, data)
        monkeypatch.setattr(store, "write", w)
        m = sv.run_multi(sids, NOW)
        assert [e["run_status"] for e in m["subnet_results"]] == ["RUN", "NOT_SAVED"] and m["overall_status"] == "PARTIAL"
        assert store.read("scans_" + sids[1]) and store.read("topology_" + sids[1])          # du lieu tung module van duoc giu
        monkeypatch.undo()
        IR.build_multi_report(store, NOW)

    def test_khong_cham_mang(self, tmp_path, monkeypatch):
        import socket
        import subprocess

        def boom(*a, **k):
            raise AssertionError("cham mang")
        for mod, names in ((socket, ("socket", "create_connection", "getaddrinfo")), (subprocess, ("Popen", "run")), (os, ("system",))):
            for n in names:
                monkeypatch.setattr(mod, n, boom)
        store, _, sids, sv = mk(tmp_path)
        assert sv.run_multi(sids, NOW)["overall_status"] == "COMPLETE"
        IR.build_multi_report(store, NOW)


# ===================================================================== ham thuan build_global
def _sub(sid, unified, tp=None, cidr=None):
    return {"snapshot_id": "int-" + sid, "overall_status": "COMPLETE", "subnet_scope": {"cidrs": [cidr or "10.%s.0.0/24" % sid]},
            "unified_devices": unified, "topology_result": tp}


def _u(ip, mac, top=None, spd=None, flags=()):
    return {"ip": ip, "discovery_status": "ACTIVE", "discovery_confidence": "HIGH", "mac": mac, "macs": [mac] if mac else [],
            "hostnames": [], "topology": top, "topology_reason": None, "link_speed": spd, "link_speed_reason": None,
            "flags": list(flags), "refs": {}}


def _top(sw="s1", port="G1", placement="ATTACHED", status="LIKELY"):
    return {"placement": placement, "placements": [placement], "status": status, "confidence": "LOW", "link_id": "L", "switch_id": sw,
            "port": port, "group_id": None, "notes": []}


def _tp(sid):
    return {"snapshot_id": "tp-" + sid, "nodes": [{"node_id": "s1", "kind": "SWITCH", "name": "S1", "macs": ["aa"], "data_status": "HAS_SWITCH_DATA"}],
            "ports": [], "port_groups": [], "links": [], "endpoints": []}


class TestBuildGlobalPure:
    M = "02:00:00:00:00:01"

    def test_mau_thuan_vi_tri_giua_subnet_la_conflict(self):
        subs = {"a": _sub("a", [_u("1.1.1.1", self.M, _top(port="G1"))], _tp("a")), "b": _sub("b", [_u("2.2.2.2", self.M, _top(port="G2"))], _tp("b"))}
        g = SM.build_global(subs)
        d = g["global_devices"][0]
        assert len(g["global_devices"]) == 1 and d["topology"]["placement"] == "CONFLICT" and d["topology"]["status"] == "CONFLICT"
        assert SM.FLAG_TOPOLOGY_DIFFERS in d["flags"] and len(d["topology"]["conflicting"]) == 2

    def test_toc_do_khac_nhau_giua_subnet_giu_ca_hai_va_co_conflict(self):
        s1 = {"speed_mbps": 1000, "group": "1000", "unknown_reason": None}
        s2 = {"speed_mbps": 100, "group": "100", "unknown_reason": None}
        subs = {"a": _sub("a", [_u("1.1.1.1", self.M, _top(), s1)], _tp("a")), "b": _sub("b", [_u("2.2.2.2", self.M, _top(), s2)], _tp("b"))}
        d = SM.build_global(subs)["global_devices"][0]
        assert d["link_speed_conflict"] is True and SM.FLAG_SPEED_DIFFERS in d["flags"]
        assert [m["link_speed"]["speed_mbps"] for m in d["memberships"]] == [1000, 100]          # khong chon mot gia tri

    def test_toc_do_unknown_o_subnet_nay_va_co_toc_do_o_subnet_kia_van_la_xung_dot_khong_tron(self):
        s1 = {"speed_mbps": 1000, "group": "1000", "unknown_reason": None}
        s2 = {"speed_mbps": None, "group": "UNKNOWN", "unknown_reason": "NO_MAC"}
        d = SM.build_global({"a": _sub("a", [_u("1.1.1.1", self.M, _top(), s1)], _tp("a")),
                             "b": _sub("b", [_u("2.2.2.2", self.M, _top(), s2)], _tp("b"))})["global_devices"][0]
        assert d["link_speed_conflict"] is True and d["memberships"][1]["link_speed"]["speed_mbps"] is None

    def test_thong_nhat_khong_co_co_conflict(self):
        s1 = {"speed_mbps": 1000, "group": "1000", "unknown_reason": None}
        subs = {"a": _sub("a", [_u("1.1.1.1", self.M, _top(), s1)], _tp("a")), "b": _sub("b", [_u("2.2.2.2", self.M, _top(), s1)], _tp("b"))}
        g = SM.build_global(subs)
        d = g["global_devices"][0]
        assert d["link_speed_conflict"] is False and d["topology"]["placement"] == "ATTACHED" and g["issues"] == 0
        assert g["switch_subnets"] == {"s1": ["a", "b"]}

    def test_subnet_khong_co_topology(self):
        g = SM.build_global({"a": _sub("a", [_u("1.1.1.1", self.M)], None)})
        assert g["shared_topology"] is None and g["global_devices"][0]["topology"] is None and g["issues"] == 0 and g["relations"] == []

    def test_cau_truc_khac_nhau_la_loi_hop_nhat(self):
        tb = _tp("b")
        tb["nodes"][0]["name"] = "KHAC"
        g = SM.build_global({"a": _sub("a", [], _tp("a")), "b": _sub("b", [], tb)})
        assert g["shared_topology"] is None and g["issues"] == 1 and g["warnings"][0]["code"] == SM.FLAG_STRUCTURE_DIFFERS

    def test_khong_doi_du_lieu_dau_vao(self):
        subs = {"a": _sub("a", [_u("1.1.1.1", self.M, _top())], _tp("a")), "b": _sub("b", [_u("2.2.2.2", self.M, _top())], _tp("b"))}
        before = copy.deepcopy(subs)
        SM.build_global(subs)
        assert subs == before

    def test_vi_tri_unplaced_khong_tinh_la_quan_he_switch_subnet(self):
        subs = {"a": _sub("a", [_u("1.1.1.1", self.M, _top(placement="UNPLACED_SEEN_ONLY_BEHIND_LINK", status="UNKNOWN"))], _tp("a"))}
        g = SM.build_global(subs)
        assert g["switch_subnets"] == {} and g["relations"][0]["placement"] == "UNPLACED_SEEN_ONLY_BEHIND_LINK"
        assert g["scope"]["topology_scope"]["scanned_subnets_without_topology_relation"] == ["a"]
        assert g["scope"]["topology_scope"]["switches"][0]["subnets_with_any_sighting"] == ["a"]

    def test_multi_overall(self):
        assert multi_overall_from(["COMPLETE", "COMPLETE"], 0) == "COMPLETE"
        assert multi_overall_from(["COMPLETE", "COMPLETE"], 1) == "PARTIAL"
        assert multi_overall_from(["COMPLETE", None], 0) == "PARTIAL"
        assert multi_overall_from(["COMPLETE", "PARTIAL"], 0) == "PARTIAL"
        assert multi_overall_from(["FAILED", None], 0) == "FAILED" and multi_overall_from([None], 0) == "FAILED"
        assert multi_overall_from(["COMPLETE", "FAILED"], 0) == "PARTIAL"


# ===================================================================== bao cao nhieu subnet
class TestMultiReport:
    def test_bao_cao(self, two):
        store, _, sids, _, m = two
        rep = IR.build_multi_report(store, NOW + timedelta(minutes=1))
        assert rep["overall_status"] == "COMPLETE" and rep["snapshot_id"] == m["snapshot_id"] and len(rep["subnets"]) == 2
        assert len(rep["devices"]) == len(m["global_devices"]) and len(rep["relations"]) == len(m["relations"])
        d = [x for x in rep["devices"] if x["device_ref"] == "mac:" + MAC0A][0]
        assert d["subnets"] == sids and d["memberships"] == ["10.99.0.10@10_99_0_0_24", "10.99.1.10@10_99_1_0_24"]
        assert d["topology_switch"] == "sw-mau-1" and d["link_speeds"] == ["10_99_0_0_24:1000/1000", "10_99_1_0_24:1000/1000"]
        assert rep["switch_subnets"]["sw-mau-1"] == sids and rep["shared_topology_available"] is True
        fr = {s["step"]: s["freshness"] for s in rep["subnets"][0]["steps"]}
        assert fr["linkspeed"] == "CURRENT" and fr["discovery"] == "STALE"

    def test_json_va_csv(self, two):
        store = two[0]
        rep = IR.build_multi_report(store, NOW)
        json.loads(IR.to_json(rep))
        for t in IR.MULTI_TABLES:
            rows = list(csv.reader(io.StringIO(IR.to_multi_csv(rep, t))))
            assert rows[0] == IR.MULTI_TABLES[t] and len(rows) == len(rep[t]) + 1 and all(len(r) == len(rows[0]) for r in rows)
        with pytest.raises(IntegrationError):
            IR.to_multi_csv(rep, "nodes")

    def test_csv_chong_cong_thuc(self, two):
        rep = IR.build_multi_report(two[0], NOW)
        rep["devices"][0]["hostnames"] = ["=HYPERLINK(1)"]
        assert "'=HYPERLINK" in IR.to_multi_csv(rep, "devices")

    def test_xuat_tep_va_loi(self, two, tmp_path, monkeypatch):
        store = two[0]
        out = tmp_path / "o"
        assert len(IR.export_multi(store, NOW, str(out), "json")) == 1 and len(IR.export_multi(store, NOW, str(out), "csv")) == 4
        assert not [f for f in os.listdir(out) if f.startswith(".")]
        with pytest.raises(IntegrationError):
            IR.export_multi(store, NOW, str(out), "xlsx")
        out2 = tmp_path / "o2"
        monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(OSError):
            IR.export_multi(store, NOW, str(out2), "json")
        monkeypatch.undo()
        assert os.listdir(out2) == []

    def test_doc_theo_id_va_loi_dau_vao(self, tmp_path):
        store, _, sids, sv = mk(tmp_path)
        a = sv.run_multi(sids, NOW)
        sv.run_multi(sids, NOW + timedelta(minutes=5))
        assert IR.build_multi_report(store, NOW, a["snapshot_id"])["snapshot_id"] == a["snapshot_id"]
        with pytest.raises(IntegrationError):
            IR.build_multi_report(store, NOW, "intm-x")
        with pytest.raises(IntegrationError):
            IR.build_multi_report(store, datetime(2026, 12, 12, 13, 41))
        with pytest.raises(IntegrationError):
            IR.build_multi_report(JsonStore(str(tmp_path / "trong")), NOW)

    @pytest.mark.parametrize("mut", [
        lambda s: s.update(schema_version="9"), lambda s: s.update(kind="X"), lambda s: s.pop("relations"),
        lambda s: s.update(overall_status="FAILED"), lambda s: s["loop_assessment"].update(state="LOOP_CONFIRMED"),
        lambda s: s["global_devices"].append(copy.deepcopy(s["global_devices"][0])),                              # device_ref trung
        lambda s: s["global_devices"][0].update(mac="02:00:00:00:00:ff"),
        lambda s: s["global_devices"][0]["memberships"].pop(),                                                   # mat ban ghi
        lambda s: s["global_devices"][0]["memberships"][0].update(ip="10.250.0.1"),
        lambda s: s["global_devices"][0]["memberships"][0].update(discovery_status="UNKNOWN"),
        lambda s: s["relations"][0].update(link_id="SWITCH_TO_ENDPOINT|bia|dat"),
        lambda s: s["relations"][0].update(device_ref="mac:khong-co"),
        lambda s: s["relations"][0].update(subnet_id="khong-co"),
        lambda s: s["switch_subnets"].update({"sw-x": ["10_99_0_0_24"]}),
        lambda s: s["subnet_switches"].update({"10_99_0_0_24": []}),
        lambda s: s["shared_topology"]["source_topology_snapshots"].update({"10_99_0_0_24": "tp-gia"}),
        lambda s: s.update(shared_topology=None),
        lambda s: s["summary"].update(global_devices=999),
        lambda s: s["subnet_results"][0].update(snapshot_id="int-gia"),
        lambda s: s["subnet_results"][0].update(overall_status="PARTIAL"),
        lambda s: s["subnet_results"][0]["source_ids"].update(discovery_scan_id="khac"),
        lambda s: s["subnet_results"][1].update(run_status="REJECTED"),
        lambda s: s["subnet_scope"].update(requested_subnet_ids=["10_99_1_0_24", "10_99_0_0_24"]),
        lambda s: s["infrastructure_devices"][0]["memberships"].append(copy.deepcopy(s["global_devices"][0]["memberships"][0])),
    ])
    def test_snapshot_nhieu_subnet_bi_sua_bao_loi(self, tmp_path, mut):
        store, _, sids, sv = mk(tmp_path)
        sv.run_multi(sids, NOW)
        IR.build_multi_report(store, NOW)
        d = store.read("integrated_multi")
        mut(d["snapshots"][-1])
        store.write("integrated_multi", d)
        with pytest.raises(IntegrationError):
            IR.build_multi_report(store, NOW)

    def test_snapshot_con_bi_sua_hoac_mat_thi_bao_loi(self, tmp_path):
        store, _, sids, sv = mk(tmp_path)
        sv.run_multi(sids, NOW)
        d = store.read("integrated_" + sids[1])
        d["snapshots"][-1]["overall_status"] = "FAILED"
        store.write("integrated_" + sids[1], d)
        with pytest.raises(IntegrationError):
            IR.build_multi_report(store, NOW)
        store.write("integrated_" + sids[1], {"subnet_id": sids[1], "snapshots": []})
        with pytest.raises(IntegrationError):
            IR.build_multi_report(store, NOW)

    def test_subnet_bi_tu_choi_phai_co_loi_ghi_nhan(self, tmp_path):
        store, _, sids, sv = mk(tmp_path)
        sv.run_multi([sids[0], "khong-co"], NOW)
        d = store.read("integrated_multi")
        d["snapshots"][-1]["errors"] = []
        store.write("integrated_multi", d)
        with pytest.raises(IntegrationError):
            IR.build_multi_report(store, NOW)


class TestInfraInGlobal:
    def test_mac_cua_switch_trong_discovery_la_ha_tang_khong_phai_thiet_bi_thuong(self):
        tp = _tp("a")                                        # node SWITCH s1, macs ["aa"]
        subs = {"a": _sub("a", [_u("1.1.1.1", "aa"), _u("1.1.1.2", self.M)], tp),
                "b": _sub("b", [_u("2.2.2.1", "aa")], _tp("b"))}
        g = SM.build_global(subs)
        assert [d["mac"] for d in g["global_devices"]] == [self.M]
        inf = g["infrastructure_devices"]
        assert len(inf) == 1 and inf[0]["device_id"] == "s1" and inf[0]["subnets"] == ["a", "b"] and len(inf[0]["memberships"]) == 2

    M = "02:00:00:00:00:01"


class TestPinningBoSung:
    def test_pin_violation_chi_o_link_speed_van_bi_phat_hien(self, tmp_path, monkeypatch):
        class HalfPin(PinnedStore):                          # chi ghim Discovery, de lo Link Speed moi hon
            def read(self, name, default=None):
                if name.startswith("linkspeed_"):
                    return self._real.read(name, default)
                return PinnedStore.read(self, name, default)
        store, reg, sids, sv = mk(tmp_path, octets=(0,))
        sid = sids[0]
        orig = LinkSpeedService.run

        def wrap(self, subnet_id, now):
            rec = orig(self, subnet_id, now)
            orig(LinkSpeedService(reg, store, FixtureSpeedAdapter.from_file(LS)), sid, now + timedelta(minutes=30))
            return rec
        monkeypatch.setattr(LinkSpeedService, "run", wrap)
        monkeypatch.setattr(ORC, "PinnedStore", HalfPin)
        snap = sv.run(sid, NOW)
        assert snap["module_status"]["topology"]["status"] == "FAILED" and "PIN_VIOLATION" in snap["errors"][-1]["message"]

    def test_validate_topology_inputs_phai_rong_khi_khong_co_topology(self, tmp_path, monkeypatch):
        store, _, sids, sv = mk(tmp_path, octets=(0,))
        sid = sids[0]
        monkeypatch.setattr(PinnedStore, "has_pinned", lambda self, name: False)
        sv.run(sid, NOW)
        monkeypatch.undo()
        IR.build_report(store, sid, NOW)
        d = store.read("integrated_" + sid)
        d["snapshots"][-1]["source_ids"]["topology_inputs"]["discovery_scan_id"] = "gia"
        store.write("integrated_" + sid, d)
        with pytest.raises(IntegrationError):
            IR.build_report(store, sid, NOW)

    def test_ip_nhieu_mac_khong_gop_theo_mac_nao(self):
        u1 = _u("1.1.1.1", None)
        u1["macs"] = ["02:00:00:00:00:01", "02:00:00:00:00:02"]
        g = SM.build_global({"a": _sub("a", [u1], _tp("a"))})
        d = g["global_devices"][0]
        assert d["device_ref"] == "ip:a:1.1.1.1" and "MULTIPLE_MACS" in d["flags"] and "NO_MAC" not in d["flags"]
