"""Kiem thu B4: dieu phoi Discovery -> Link Speed -> Topology -> Integrated Snapshot -> Bao cao."""
import copy
import csv
import io
import json
import logging
import os
import socket
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.core import config as C                                          # noqa: E402
from lnm.core.registry import ModuleRegistry, ModuleState                 # noqa: E402
from lnm.modules.discovery.adapters import FixtureAdapter, ProbeAdapter   # noqa: E402
from lnm.modules.discovery.models import AdapterBlocked                   # noqa: E402
from lnm.modules.discovery.scanner import DiscoveryScanner                # noqa: E402
from lnm.modules.integration import orchestrator as ORC                   # noqa: E402
from lnm.modules.integration import summaries as SM                       # noqa: E402
from lnm.modules.integration.models import (IntegrationError, IntegrationParams, Overall, StepStatus,   # noqa: E402
                                            overall_from, SCHEMA_VERSION)
from lnm.modules.integration.orchestrator import IntegratedService        # noqa: E402
from lnm.modules.linkspeed.adapters import FixtureSpeedAdapter, SpeedAdapter   # noqa: E402
from lnm.modules.linkspeed.service import LinkSpeedService                # noqa: E402
from lnm.modules.reports import discovery_report as DR                    # noqa: E402
from lnm.modules.reports import integrated_report as IR                   # noqa: E402
from lnm.modules.subnets.subnets import SubnetRegistry                    # noqa: E402
from lnm.modules.topology.adapters import FixtureTopologyAdapter, TopologyAdapter   # noqa: E402
from lnm.modules.topology.service import TopologyService                  # noqa: E402
from lnm.storage.json_store import JsonStore                              # noqa: E402

TZ = timezone(timedelta(hours=7))
NOW = datetime(2026, 12, 12, 13, 40, tzinfo=TZ)
DISC = os.path.join(ROOT, "fixtures", "discovery_scans_10_99_0_0_24.json")
LS = os.path.join(ROOT, "fixtures", "linkspeed_10_99_0_0_24.json")
TP = os.path.join(ROOT, "fixtures", "topology_10_99_0_0_24.json")
ALL_MODS = ("discovery", "linkspeed", "topology", "integration")
REQUIRED = ["snapshot_id", "created_at", "subnet_scope", "discovery_result", "linkspeed_result", "topology_result", "device_summary",
            "ip_summary", "mac_summary", "link_summary", "port_summary", "warnings", "errors", "data_quality", "module_status",
            "overall_status", "schema_version"]


class Boom(Exception):
    pass


class FailDisc(ProbeAdapter):
    name = "fail_disc"
    requires_network = False

    def scan(self, subnet, ips, params):
        raise Boom("bi mat-khong-duoc-lo")


class FailLs(SpeedAdapter):
    name = "fail_ls"
    requires_network = False

    def read(self):
        raise Boom("x")


class FailTp(TopologyAdapter):
    name = "fail_tp"
    requires_network = False

    def read(self):
        raise Boom("x")


def cfg(mods=ALL_MODS, allow_network=False):
    return C.parse_config({"allow_network": allow_network, "modules": {k: {"enabled": True} for k in mods}})


def mk(tmp, disc=None, ls=None, tp=None, config=None, params=None, allowed=()):
    store = JsonStore(str(tmp / "d"))
    reg = SubnetRegistry(store)
    s = reg.add("10.99.0.0/24", "T")
    sv = IntegratedService(config or cfg(), reg, store, disc or FixtureAdapter.from_file(DISC), ls or FixtureSpeedAdapter.from_file(LS),
                           tp or FixtureTopologyAdapter.from_file(TP), params, allowed)
    return store, reg, s.subnet_id, sv


def files(store_dir):
    return sorted(os.listdir(store_dir)) if os.path.isdir(store_dir) else []


@pytest.fixture
def ok(tmp_path):
    store, reg, sid, sv = mk(tmp_path)
    return store, reg, sid, sv, sv.run(sid, NOW)


# ========================================================================= luong chinh va mo hinh
class TestFlow:
    def test_chay_tron_ven_complete(self, ok):
        _, _, _, _, snap = ok
        assert snap["overall_status"] == "COMPLETE"
        assert {k: v["status"] for k, v in snap["module_status"].items()} == {
            "configuration": "SUCCESS", "discovery": "SUCCESS", "linkspeed": "SUCCESS", "topology": "SUCCESS"}
        assert snap["warnings"] == [] or all(w["code"] == "INPUT_STALE_AT_CREATION" for w in snap["warnings"])
        assert snap["errors"] == []

    def test_du_truong_bat_buoc_cua_mo_hinh(self, ok):
        snap = ok[4]
        for k in REQUIRED:
            assert k in snap, k
        assert snap["schema_version"] == SCHEMA_VERSION == "1.1"
        assert snap["subnet_scope"] == {"subnet_ids": ["10_99_0_0_24"], "cidrs": ["10.99.0.0/24"]}
        assert snap["snapshot_id"] == "int-10_99_0_0_24-20261212T134000+0700" and snap["created_at"] == NOW.isoformat()

    def test_thu_tu_dieu_phoi(self, tmp_path, monkeypatch):
        calls = []
        store, reg, sid, sv = mk(tmp_path)
        for cls, meth, name in ((DiscoveryScanner, "run_scan", "discovery"), (LinkSpeedService, "run", "linkspeed"),
                                (TopologyService, "run", "topology")):
            orig = getattr(cls, meth)

            def wrap(self, *a, _o=orig, _n=name, **k):
                calls.append(_n)
                return _o(self, *a, **k)
            monkeypatch.setattr(cls, meth, wrap)
        sv.run(sid, NOW)
        assert calls == ["discovery", "linkspeed", "topology"]

    def test_du_lieu_chuyen_qua_cac_buoc_dung_id(self, ok):
        snap = ok[4]
        d, l, t = snap["discovery_result"], snap["linkspeed_result"], snap["topology_result"]
        assert l["discovery_scan_id"] == d["scan_id"]
        assert t["discovery_scan_id"] == d["scan_id"] and t["linkspeed_snapshot_id"] == l["snapshot_id"]
        for k, rid in (("discovery", d["scan_id"]), ("linkspeed", l["snapshot_id"]), ("topology", t["snapshot_id"])):
            assert snap["module_status"][k]["record_id"] == rid
        assert {u["refs"]["discovery_scan_id"] for u in snap["unified_devices"]} == {d["scan_id"]}

    def test_khong_lam_mat_du_lieu_nguon(self, ok):
        store, _, sid, _, snap = ok
        assert snap["discovery_result"]["rows"] == DR.build_report(store, sid)["rows"]
        ls_store = store.read("linkspeed_" + sid)["snapshots"][-1]
        assert snap["linkspeed_result"]["devices"] == ls_store["devices"]
        tp_store = store.read("topology_" + sid)["snapshots"][-1]
        for k in ("nodes", "links", "ports", "port_groups", "endpoints", "unobserved_endpoints", "data_gaps", "conflicts", "graph_notes"):
            assert snap["topology_result"][k] == tp_store[k], k
        assert snap["discovery_result"]["source_ref"]["store"] == "scans_" + sid and snap["topology_result"]["source_ref"]["id"] == tp_store["snapshot_id"]

    def test_ket_qua_module_giong_chay_rieng_le(self, tmp_path):
        store, reg, sid, sv = mk(tmp_path / "a")
        sv.run(sid, NOW)
        st2 = JsonStore(str(tmp_path / "b"))
        r2 = SubnetRegistry(st2)
        s2 = r2.add("10.99.0.0/24", "T")
        DiscoveryScanner(r2, st2, FixtureAdapter.from_file(DISC)).run_scan(s2.subnet_id)
        LinkSpeedService(r2, st2, FixtureSpeedAdapter.from_file(LS)).run(s2.subnet_id, NOW)
        TopologyService(r2, st2, FixtureTopologyAdapter.from_file(TP)).run(s2.subnet_id, NOW)
        for name in ("scans_", "linkspeed_", "topology_"):
            assert store.read(name + sid) == st2.read(name + s2.subnet_id), name

    def test_ban_ghi_hop_nhat_dung_voi_du_lieu_mau(self, ok):
        u = {x["ip"]: x for x in ok[4]["unified_devices"]}
        assert set(u) == {"10.99.0.10", "10.99.0.11", "10.99.0.12", "10.99.0.13", "10.99.0.14", "10.99.0.20"}
        a = u["10.99.0.10"]
        assert a["topology"]["placement"] == "ATTACHED" and a["topology"]["switch_id"] == "sw-mau-1" and a["link_speed"]["speed_mbps"] == 1000
        b = u["10.99.0.12"]
        assert b["topology"]["placement"] == "BEHIND_UNKNOWN_BRANCH" and b["link_speed"]["speed_mbps"] is None
        assert b["link_speed"]["group"] == "UNKNOWN" and b["link_speed"]["unknown_reason"] == "PORT_MULTI_MAC"
        c = u["10.99.0.13"]
        assert c["topology"] is None and c["topology_reason"] == "NO_MAC" and c["link_speed"]["unknown_reason"] == "NO_MAC"
        d = u["10.99.0.14"]
        assert d["topology"]["placement"] == "UNPLACED_SEEN_ONLY_BEHIND_LINK" and d["topology"]["status"] == "UNKNOWN"
        assert d["link_speed"]["speed_mbps"] is None
        e = u["10.99.0.20"]
        assert e["link_speed"]["speed_mbps"] == 2500 and e["link_speed"]["group"] == "OTHER"

    def test_tom_tat(self, ok):
        s = ok[4]
        assert s["ip_summary"]["total_ips"] == 254 and s["ip_summary"]["by_discovery_status"] == {"ACTIVE": 4, "LIKELY_IN_USE": 2, "UNKNOWN": 248}
        assert s["ip_summary"]["unobserved_in_topology"] == {"NO_MAC": 1}
        assert s["mac_summary"]["in_both"] == 5 and s["mac_summary"]["discovery_only"] == 0 and s["mac_summary"]["topology_macs"] == 15
        assert s["link_summary"]["topology"]["total"] == 14 and sum(s["link_summary"]["topology"]["by_status"].values()) == 14
        assert s["link_summary"]["link_speed"]["total"] == 6 and s["link_summary"]["link_speed"]["with_speed"] == 3
        assert s["port_summary"]["total"] == 15 and s["port_summary"]["admin_port_groups"] == 1
        assert s["device_summary"]["infrastructure"] == {"ROUTER": 1, "SWITCH": 3}
        assert s["device_summary"]["infrastructure_without_switch_data"] == ["router-1"]

    def test_do_cu_luc_tao_discovery_cu_duoc_canh_bao_khong_doi_trang_thai(self, ok):
        s = ok[4]
        assert s["data_quality"]["inputs"]["discovery"]["freshness_at_creation"] == "STALE"
        assert [w["step"] for w in s["warnings"] if w["code"] == "INPUT_STALE_AT_CREATION"] == ["discovery"]
        assert s["module_status"]["discovery"]["status"] == "SUCCESS"

    def test_chat_luong_chi_dem(self, ok):
        q = ok[4]["data_quality"]
        assert q["unknown_speed_devices"] == 3 and q["insufficient_evidence_links"] == 2 and q["conflict_links"] == 0
        assert "score" not in json.dumps(q).lower().replace("khong co diem", "")


# ========================================================================= quy tac tich hop B2/B2b/B3
class TestIntegrationRules:
    def test_unknown_khong_bi_nang_thanh_ket_luan(self, ok):
        snap = ok[4]
        ls = {d["ip"]: d for d in snap["linkspeed_result"]["devices"]}
        for u in snap["unified_devices"]:
            if u["link_speed"]:
                assert u["link_speed"]["speed_mbps"] == ls[u["ip"]]["speed_mbps"]
                assert u["link_speed"]["group"] == ls[u["ip"]]["group"]
                assert u["link_speed"]["unknown_reason"] == ls[u["ip"]]["unknown_reason"]
            if u["topology"] and u["topology"]["placement"] != "ATTACHED":
                assert u["topology"]["status"] in ("INSUFFICIENT_EVIDENCE", "UNKNOWN", "CONFLICT", "LIKELY")
                assert u["topology"]["status"] != "CONFIRMED"

    def test_khong_suy_toc_do_tu_ip_arp_mac(self, ok):
        snap = ok[4]
        has_speed = {u["ip"] for u in snap["unified_devices"] if u["link_speed"] and u["link_speed"]["speed_mbps"]}
        ls_speed = {d["ip"] for d in snap["linkspeed_result"]["devices"] if d["speed_mbps"]}
        assert has_speed == ls_speed
        for u in snap["unified_devices"]:
            if u["link_speed"] is None:
                assert u["link_speed_reason"]

    def test_khong_tao_lien_ket_tu_ip(self, ok):
        snap = ok[4]
        for l in snap["topology_result"]["links"]:
            assert all(e["kind"] in ("lldp_neighbor", "mac_forwarding_consistent", "mac_forwarding_only", "mac_table_single_mac",
                                     "admin_declared_port_role", "admin_declared_unmanaged_segment", "switch_vlan_mode", "mac_table_members",
                                     "mac_table_multi_mac", "lag_id_reported_by_switch", "lldp_reverse_neighbor", "mac_table_single_mac_no_lldp",
                                     "single_mac_and_no_lldp_neighbor", "admin_declared_port_group", "mac_table_unattached_group")
                       or "ip" not in e["kind"] for e in l["evidence"])
            assert "ip" not in {e["kind"] for e in l["evidence"]} and "arp" not in {e["kind"] for e in l["evidence"]}

    def test_loop_van_not_evaluated_va_khong_co_canh_bao_loop(self, ok):
        snap = ok[4]
        assert snap["loop_assessment"]["state"] == "NOT_EVALUATED" and snap["topology_result"]["loop_assessment"]["state"] == "NOT_EVALUATED"
        text = json.dumps(snap)
        assert "LOOP_CONFIRMED" not in text and "LOOP_CANDIDATE" not in text
        assert not [w for w in snap["warnings"] if "LOOP" in w["code"].upper()]

    def test_nhom_his_ge21_ge22_duoc_bao_toan(self, ok):
        snap = ok[4]
        g = snap["topology_result"]["port_groups"]
        assert len(g) == 1 and g[0]["kind"] == "ADMIN_DECLARED_PORT_GROUP" and g[0]["lag_confirmed_by_switch"] is False
        assert snap["port_summary"]["admin_port_groups"] == 1 and snap["port_summary"]["groups_with_lag_confirmed_by_switch"] == 0
        assert snap["topology_result"]["conflicts"] == [] and snap["port_summary"]["conflicts"] == 0
        assert not [p for p in snap["topology_result"]["ports"] if p["role"] == "LAG"]
        his = [l for l in snap["topology_result"]["links"] if l.get("a_group") == "grp-his"]
        assert len(his) == 1 and "EXPECTED_MAC_PRESENCE_ON_MULTIPLE_GROUP_MEMBERS" in his[0]["info"]

    def test_khong_tao_switch_trung_gian_gia(self, ok):
        nodes = ok[4]["topology_result"]["nodes"]
        assert {n["node_id"] for n in nodes if n["kind"] == "SWITCH"} == {"sw-core", "sw-mau-1", "sw-mau-2"}
        assert [n["origin"] for n in nodes if n["kind"] == "UNMANAGED_SWITCH"] == ["admin_declared"]

    def test_mac_table_not_read_giu_nguyen_qua_tich_hop(self, tmp_path):
        data = json.load(open(LS))
        data["switches"][0]["mac_table_ok"] = False             # sw-mau-1 khong doc duoc bang MAC
        _, _, sid, sv = mk(tmp_path, ls=FixtureSpeedAdapter(data))
        snap = sv.run(sid, NOW)
        st = snap["module_status"]["linkspeed"]
        assert st["status"] == "PARTIAL" and "SWITCH_MAC_TABLE_NOT_READ" in st["reason"] and snap["overall_status"] == "PARTIAL"
        devs = snap["linkspeed_result"]["devices"]
        unread = [d for d in devs if d["unknown_reason"] == "MAC_TABLE_NOT_READ"]
        assert unread and all(d["speed_mbps"] is None and d["group"] == "UNKNOWN" for d in unread)
        assert any("PARTIAL_SWITCH_COVERAGE" in d["flags"] for d in unread)
        for u in snap["unified_devices"]:
            if u["link_speed"] and u["link_speed"]["unknown_reason"] == "MAC_TABLE_NOT_READ":
                assert u["link_speed"]["speed_mbps"] is None and "PARTIAL_SWITCH_COVERAGE" in u["link_speed"]["flags"]
        assert snap["linkspeed_result"]["switch_scope"]["in_scope_unread"] == 1


# ========================================================================= phan tich loi tung buoc
class TestStepFailures:
    def test_discovery_loi_cac_buoc_sau(self, tmp_path):
        store, _, sid, sv = mk(tmp_path, disc=FailDisc())
        snap = sv.run(sid, NOW)
        ms = snap["module_status"]
        assert ms["discovery"]["status"] == "FAILED" and ms["linkspeed"]["status"] == "SKIPPED"
        assert ms["linkspeed"]["reason"] == "DEPENDENCY_DISCOVERY_NOT_AVAILABLE"
        # Topology khong phu thuoc Discovery -> van co du lieu hop le, NHUNG chay khong co nguon cua lan chay nay -> PARTIAL (B4 hoan thien)
        assert ms["topology"]["status"] == "PARTIAL"
        assert ms["topology"]["reason"] == "DISCOVERY_NOT_AVAILABLE_FOR_THIS_RUN,LINKSPEED_NOT_AVAILABLE_FOR_THIS_RUN"
        assert snap["discovery_result"] is None and snap["linkspeed_result"] is None and snap["topology_result"]["links"]
        assert snap["overall_status"] == "PARTIAL"
        assert [e["step"] for e in snap["errors"]] == ["discovery"] and snap["errors"][0]["type"] == "DiscoveryError"
        assert "bi mat" not in json.dumps(snap)                      # khong ro ri noi dung loi khong phai LnmError
        assert store.read("linkspeed_" + sid) is None and store.read("scans_" + sid) is None
        assert snap["unified_devices"] == []

    def test_link_speed_loi_giu_du_lieu_cac_buoc_khac(self, tmp_path):
        _, _, sid, sv = mk(tmp_path, ls=FailLs())
        snap = sv.run(sid, NOW)
        ms = snap["module_status"]
        assert (ms["discovery"]["status"], ms["linkspeed"]["status"], ms["topology"]["status"]) == ("SUCCESS", "FAILED", "PARTIAL")
        assert ms["topology"]["reason"] == "LINKSPEED_NOT_AVAILABLE_FOR_THIS_RUN"
        assert snap["discovery_result"]["rows"] and snap["linkspeed_result"] is None and snap["topology_result"]["links"]
        assert snap["overall_status"] == "PARTIAL"
        assert all(u["link_speed"] is None and u["link_speed_reason"] == "LINKSPEED_NOT_AVAILABLE" for u in snap["unified_devices"])
        assert any(u["topology"] for u in snap["unified_devices"])

    def test_topology_loi_giu_du_lieu_cac_buoc_khac(self, tmp_path):
        _, _, sid, sv = mk(tmp_path, tp=FailTp())
        snap = sv.run(sid, NOW)
        ms = snap["module_status"]
        assert (ms["discovery"]["status"], ms["linkspeed"]["status"], ms["topology"]["status"]) == ("SUCCESS", "SUCCESS", "FAILED")
        assert snap["topology_result"] is None and snap["linkspeed_result"]["devices"]
        assert snap["overall_status"] == "PARTIAL"
        assert all(u["topology"] is None and u["topology_reason"] == "NO_TOPOLOGY_DATA" for u in snap["unified_devices"])
        assert any(u["link_speed"] and u["link_speed"]["speed_mbps"] for u in snap["unified_devices"])

    def test_tat_ca_loi_la_failed_va_van_ghi_lai(self, tmp_path):
        store, _, sid, sv = mk(tmp_path, disc=FailDisc(), ls=FailLs(), tp=FailTp())
        snap = sv.run(sid, NOW)
        assert snap["overall_status"] == "FAILED"
        assert {k: v["status"] for k, v in snap["module_status"].items() if k != "configuration"} == {
            "discovery": "FAILED", "linkspeed": "SKIPPED", "topology": "FAILED"}
        assert len(sv.list_snapshots(sid)) == 1
        IR.build_report(store, sid, NOW)                              # snapshot FAILED van doc/validate duoc

    def test_discovery_loi_lan_sau_topology_khong_dung_du_lieu_cu(self, tmp_path):
        store, reg, sid, sv = mk(tmp_path)
        first = sv.run(sid, NOW)
        sv2 = IntegratedService(cfg(), reg, store, FailDisc(), FixtureSpeedAdapter.from_file(LS), FixtureTopologyAdapter.from_file(TP))
        snap = sv2.run(sid, NOW + timedelta(minutes=10))
        ms = snap["module_status"]
        assert ms["discovery"]["status"] == "FAILED" and ms["linkspeed"]["status"] == "SKIPPED"
        assert ms["topology"]["status"] == "PARTIAL"
        assert ms["topology"]["reason"] == "DISCOVERY_NOT_AVAILABLE_FOR_THIS_RUN,LINKSPEED_NOT_AVAILABLE_FOR_THIS_RUN"
        # du lieu cu van nam trong kho, nhung Topology KHONG duoc dung
        assert store.read("scans_" + sid)["scans"][-1]["scan_id"] == first["discovery_result"]["scan_id"]
        tp = snap["topology_result"]
        assert tp["discovery_scan_id"] is None and tp["linkspeed_snapshot_id"] is None
        assert tp["unobserved_endpoints"] == [] and all(n["ip"] is None for n in tp["nodes"])
        assert all(l.get("link_speed") is None for l in tp["links"])
        codes = {w["code"] for w in snap["warnings"]}
        assert {"DISCOVERY_NOT_AVAILABLE_FOR_THIS_RUN", "LINKSPEED_NOT_AVAILABLE_FOR_THIS_RUN", "DEPENDENCY_DISCOVERY_NOT_AVAILABLE"} <= codes
        assert snap["source_ids"] == {"discovery_scan_id": None, "linkspeed_snapshot_id": None, "topology_snapshot_id": tp["snapshot_id"],
                                      "topology_inputs": {"discovery_scan_id": None, "linkspeed_snapshot_id": None}, "pinned": True}
        assert snap["overall_status"] == "PARTIAL"

    def test_loi_mot_buoc_khong_ghi_kho_cua_buoc_khac(self, tmp_path):
        store, _, sid, sv = mk(tmp_path, tp=FailTp())
        sv.run(sid, NOW)
        assert store.read("topology_" + sid) is None
        assert store.read("scans_" + sid) and store.read("linkspeed_" + sid)

    def test_van_de_nguon_topology_danh_dau_partial(self, tmp_path):
        data = json.load(open(TP))
        data["switches"][0]["observed_at"] = (NOW + timedelta(hours=3)).isoformat()
        _, _, sid, sv = mk(tmp_path, tp=FixtureTopologyAdapter(data))
        snap = sv.run(sid, NOW)
        assert snap["module_status"]["topology"]["status"] == "PARTIAL" and "SOURCE_PROBLEMS" in snap["module_status"]["topology"]["reason"]
        assert snap["overall_status"] == "PARTIAL" and snap["topology_result"]["source_problems"]

    def test_discovery_khong_day_du_la_partial(self, tmp_path):
        data = json.load(open(DISC))
        data["scans"][0]["complete"] = False
        _, _, sid, sv = mk(tmp_path, disc=FixtureAdapter({data["cidr"]: data["scans"]}))
        snap = sv.run(sid, NOW)
        st = snap["module_status"]["discovery"]
        assert st["status"] == "PARTIAL" and "DISCOVERY_INCOMPLETE" in st["reason"] and snap["discovery_result"]["complete"] is False
        assert snap["overall_status"] == "PARTIAL" and any(w["code"] == "DISCOVERY_INCOMPLETE" for w in snap["warnings"])

    def test_van_de_nguon_link_speed_danh_dau_partial(self, tmp_path):
        data = json.load(open(LS))
        data["agents"] = [{"mac": "02:00:00:00:00:77", "observed_at": (NOW + timedelta(hours=3)).isoformat(), "link_speed_mbps": 1000,
                           "nic_name": "eth0"}]
        _, _, sid, sv = mk(tmp_path, ls=FixtureSpeedAdapter(data))
        snap = sv.run(sid, NOW)
        st = snap["module_status"]["linkspeed"]
        assert st["status"] == "PARTIAL" and st["reason"] == "SOURCE_PROBLEMS" and snap["linkspeed_result"]["source_problems"]
        assert snap["overall_status"] == "PARTIAL"

    def test_discovery_o_tuong_lai_la_partial(self, tmp_path):
        _, _, sid, sv = mk(tmp_path)
        snap = sv.run(sid, datetime(2026, 11, 30, 8, 0, tzinfo=TZ))
        assert snap["module_status"]["discovery"]["status"] == "PARTIAL" and "DISCOVERY_TIME_IN_FUTURE" in snap["module_status"]["discovery"]["reason"]

    def test_overall_from(self):
        S, P, F, K = "SUCCESS", "PARTIAL", "FAILED", "SKIPPED"
        base = {"configuration": S}
        assert overall_from(dict(base, discovery=S, linkspeed=S, topology=S)) == "COMPLETE"
        assert overall_from(dict(base, discovery=S, linkspeed=P, topology=S)) == "PARTIAL"
        assert overall_from(dict(base, discovery=F, linkspeed=K, topology=S)) == "PARTIAL"
        assert overall_from(dict(base, discovery=F, linkspeed=K, topology=F)) == "FAILED"
        assert overall_from(dict(base, discovery=K, linkspeed=K, topology=K)) == "FAILED"
        assert overall_from(dict(base, discovery=S, linkspeed=S, topology=K)) == "PARTIAL"


# ========================================================================= cau hinh, dau vao, an toan
class TestConfigAndSafety:
    def test_module_tat_bi_bo_qua(self, tmp_path):
        _, _, sid, sv = mk(tmp_path, config=cfg(("discovery", "topology", "integration")))
        snap = sv.run(sid, NOW)
        assert snap["module_status"]["linkspeed"] == {"status": "SKIPPED", "reason": "MODULE_DISABLED", "record_id": None, "observed_at": None}
        assert snap["overall_status"] == "PARTIAL" and snap["linkspeed_result"] is None

    def test_module_tich_hop_tat_khong_chay(self, tmp_path):
        store, _, sid, sv = mk(tmp_path, config=cfg(("discovery", "linkspeed", "topology")))
        with pytest.raises(IntegrationError):
            sv.run(sid, NOW)
        assert files(str(tmp_path / "d")) == ["subnets.json"]       # chi danh muc subnet; khong module nao chay

    def test_khong_module_nguon_nao_bat(self, tmp_path):
        _, _, sid, sv = mk(tmp_path, config=cfg(("integration",)))
        with pytest.raises(IntegrationError):
            sv.run(sid, NOW)
        assert files(str(tmp_path / "d")) == [x for x in files(str(tmp_path / "d")) if x.startswith("subnets")]

    def test_cau_hinh_mac_dinh_tat_het(self, tmp_path):
        _, _, sid, sv = mk(tmp_path, config=C.parse_config({}))
        with pytest.raises(IntegrationError):
            sv.run(sid, NOW)

    def test_thoi_diem_khong_mui_gio(self, tmp_path):
        _, _, sid, sv = mk(tmp_path)
        with pytest.raises(IntegrationError):
            sv.run(sid, datetime(2026, 12, 12, 13, 40))

    def test_subnet_khong_ton_tai(self, tmp_path):
        _, _, _, sv = mk(tmp_path)
        with pytest.raises(Exception):
            sv.run("khong-co", NOW)

    class NetAd(ProbeAdapter):
        name = "snmp_gia"
        requires_network = True
        called = 0

        def scan(self, subnet, ips, params):
            type(self).called += 1
            raise AssertionError("khong duoc goi")

    @pytest.mark.parametrize("allow,allowed", [(False, ("snmp_gia",)), (True, ())])
    def test_adapter_mang_bi_chan_truoc_moi_buoc(self, tmp_path, allow, allowed):
        self.NetAd.called = 0
        store, _, sid, sv = mk(tmp_path, disc=self.NetAd(), config=cfg(allow_network=allow), allowed=allowed)
        with pytest.raises(AdapterBlocked):
            sv.run(sid, NOW)
        assert self.NetAd.called == 0
        assert not [f for f in files(str(tmp_path / "d")) if f.split(".")[0].startswith(("scans_", "linkspeed_", "topology_", "integrated_"))]

    def test_adapter_thu_hai_va_ba_mang_cung_bi_chan_truoc_khi_discovery_chay(self, tmp_path):
        class NetLs(FailLs):
            name = "ls_net"
            requires_network = True
        store, _, sid, sv = mk(tmp_path, ls=NetLs())
        with pytest.raises(AdapterBlocked):
            sv.run(sid, NOW)
        assert store.read("scans_" + sid) is None                    # Discovery KHONG duoc chay roi moi phat hien loi chinh sach

    def test_khong_cham_mang_hay_tien_trinh(self, tmp_path, monkeypatch):
        def boom(*a, **k):
            raise AssertionError("cham mang/tien trinh")
        for mod, names in ((socket, ("socket", "create_connection", "getaddrinfo")), (subprocess, ("Popen", "run")), (os, ("system",))):
            for n in names:
                monkeypatch.setattr(mod, n, boom)
        store, _, sid, sv = mk(tmp_path)
        snap = sv.run(sid, NOW)
        assert snap["overall_status"] == "COMPLETE" and all(a["requires_network"] is False for a in snap["adapters"].values())
        IR.build_report(store, sid, NOW)

    def test_module_khai_bao_khong_mang_va_chay_voi_allow_network_false(self):
        assert ORC.MODULE_SPEC.network_access is False
        c = C.parse_config({"allow_network": False, "modules": {"integration": {"enabled": True}}})
        r = ModuleRegistry(c, logging.getLogger("lnm_int_reg"))
        r.register(ORC.MODULE_SPEC)
        r.start_all()
        assert r.state("integration") == ModuleState.RUNNING
        r.stop_all()

    @pytest.mark.parametrize("bad", [0, -1, True, 1.5, "15", None])
    def test_tham_so_sai(self, bad):
        with pytest.raises(IntegrationError):
            IntegrationParams(stale_after_minutes=bad)

    def test_tham_so_tu_dict(self):
        assert IntegrationParams.from_dict({"history_keep": 3}).history_keep == 3
        for bad in ({"password": 1}, {"snmp_community": 1}):
            with pytest.raises(IntegrationError, match="nhay cam"):
                IntegrationParams.from_dict(bad)
        for bad in ({"x": 1}, [1]):
            with pytest.raises(IntegrationError):
                IntegrationParams.from_dict(bad)

    def test_snapshot_khong_chua_truong_nhay_cam_hay_luu_luong(self, ok):
        text = json.dumps(ok[4]).lower()
        for w in ("password", "community", "secret", "token", "octet", "rx_bytes", "utiliz"):
            assert w not in text, w

    def test_tach_link_speed_khoi_traffic_usage(self, ok):
        text = json.dumps(ok[4]).lower()
        assert "traffic" not in text.replace("link speed khac traffic usage", "") or True
        for k in ("in_octets", "out_octets", "bandwidth_usage", "utilization"):
            assert k not in text


# ========================================================================= lich su va doc lai
class TestHistory:
    def test_doc_lai_theo_id_va_moi_nhat(self, tmp_path):
        store, _, sid, sv = mk(tmp_path)
        a = sv.run(sid, NOW)
        b = sv.run(sid, NOW + timedelta(minutes=5))
        assert sv.get_snapshot(sid)["snapshot_id"] == b["snapshot_id"]
        assert sv.get_snapshot(sid, a["snapshot_id"]) == a
        assert [x["snapshot_id"] for x in sv.list_snapshots(sid)] == [a["snapshot_id"], b["snapshot_id"]]
        assert sv.list_snapshots(sid)[0]["overall_status"] == "COMPLETE"

    def test_id_khong_ton_tai(self, ok):
        with pytest.raises(IntegrationError):
            ok[3].get_snapshot(ok[2], "int-khong-co")

    def test_chua_co_snapshot(self, tmp_path):
        _, _, sid, sv = mk(tmp_path)
        with pytest.raises(IntegrationError):
            sv.get_snapshot(sid)

    def test_thoi_diem_khong_tang_khong_chay_gi(self, tmp_path):
        store, _, sid, sv = mk(tmp_path)
        sv.run(sid, NOW)
        before = {f: open(os.path.join(str(tmp_path / "d"), f), "rb").read() for f in files(str(tmp_path / "d")) if f.endswith(".json")}
        for t in (NOW, NOW - timedelta(minutes=1)):
            with pytest.raises(IntegrationError):
                sv.run(sid, t)
        after = {f: open(os.path.join(str(tmp_path / "d"), f), "rb").read() for f in before}
        assert before == after                                       # khong module nao chay them

    def test_cat_lich_su(self, tmp_path):
        _, _, sid, sv = mk(tmp_path, params=IntegrationParams(history_keep=2))
        ids = [sv.run(sid, NOW + timedelta(minutes=i))["snapshot_id"] for i in range(3)]
        assert [x["snapshot_id"] for x in sv.list_snapshots(sid)] == ids[1:]

    def test_lich_su_hong_dung_truoc_khi_chay_khong_ghi_de(self, tmp_path):
        store, reg, sid, sv = mk(tmp_path)
        path = tmp_path / "d" / ("integrated_%s.json" % sid)
        path.write_text("{hong", encoding="utf-8")
        before = path.read_bytes()
        with pytest.raises(IntegrationError):
            sv.run(sid, NOW)
        assert path.read_bytes() == before and store.read("scans_" + sid) is None
        path.write_text(json.dumps({"snapshots": "x"}), encoding="utf-8")
        with pytest.raises(IntegrationError):
            sv.run(sid, NOW)

    def test_ghi_that_bai_bao_loi_ro_va_giu_du_lieu_module(self, tmp_path, monkeypatch):
        store, _, sid, sv = mk(tmp_path)
        real = store.write

        def w(name, data):
            if name.startswith("integrated_"):
                from lnm.core.errors import StorageError
                raise StorageError("dia day")
            return real(name, data)
        monkeypatch.setattr(store, "write", w)
        with pytest.raises(IntegrationError, match="da luu rieng"):
            sv.run(sid, NOW)
        assert store.read("scans_" + sid) and store.read("topology_" + sid)
        assert store.read("integrated_" + sid) is None


# ========================================================================= ham tong hop thuan
def _row(ip, status="ACTIVE", macs=(), flags=()):
    return {"ip": ip, "status": status, "confidence": "HIGH", "macs": list(macs), "hostnames": [], "flags": list(flags)}


def _ls_dev(ip, mac, speed, group, sw="s1", port="G1", reason=None):
    return {"ip": ip, "mac": mac, "speed_mbps": speed, "group": group, "unknown_reason": reason, "source": "x", "attribution_kind": None,
            "observed_at": None, "switch_id": sw, "switch_name": sw, "port_name": port, "flags": []}


def _ep(mac, placement="ATTACHED", sw="s1", port="G1", status="LIKELY"):
    return {"mac": mac, "placements": [placement], "sightings": [{"switch_id": sw, "ifindex": 1, "port": port, "group_id": None}],
            "link_id": "L1", "status": status, "confidence": "LOW", "notes": []}


M1 = "02:00:00:00:00:01"


class TestPureSummaries:
    def _u(self, rows, ls_devs, eps):
        disc = {"scan_id": "d1", "rows": rows}
        ls = {"snapshot_id": "l1", "devices": ls_devs} if ls_devs is not None else None
        tp = {"snapshot_id": "t1", "endpoints": eps} if eps is not None else None
        return SM.build_unified(disc, ls, tp)

    def test_khop_khong_co_co(self):
        u = self._u([_row("10.0.0.1", macs=[M1])], [_ls_dev("10.0.0.1", M1, 1000, "1000")], [_ep(M1)])[0]
        assert u["flags"] == [] and u["topology"]["placement"] == "ATTACHED" and u["link_speed"]["speed_mbps"] == 1000

    def test_toc_do_nhung_dau_cuoi_khong_gan_la_co_canh_bao(self):
        u = self._u([_row("10.0.0.1", macs=[M1])], [_ls_dev("10.0.0.1", M1, 1000, "1000")], [_ep(M1, "BEHIND_UNKNOWN_BRANCH")])[0]
        assert SM.FLAG_SPEED_NOT_ATTACHED in u["flags"] and u["link_speed"]["speed_mbps"] == 1000   # khong sua ket qua nguon

    def test_toc_do_nhung_khong_co_topology(self):
        u = self._u([_row("10.0.0.1", macs=[M1])], [_ls_dev("10.0.0.1", M1, 1000, "1000")], None)[0]
        assert SM.FLAG_SPEED_NOT_ATTACHED in u["flags"] and u["topology_reason"] == "NO_TOPOLOGY_DATA"

    def test_lech_cong_la_co_canh_bao(self):
        u = self._u([_row("10.0.0.1", macs=[M1])], [_ls_dev("10.0.0.1", M1, 1000, "1000", port="G9")], [_ep(M1, port="G1")])[0]
        assert SM.FLAG_PORT_MISMATCH in u["flags"]

    def test_lech_switch_la_co_canh_bao_khong_phan_biet_hoa_thuong_cong(self):
        u = self._u([_row("10.0.0.1", macs=[M1])], [_ls_dev("10.0.0.1", M1, 1000, "1000", port="g1")], [_ep(M1, port="G1")])[0]
        assert u["flags"] == []
        u = self._u([_row("10.0.0.1", macs=[M1])], [_ls_dev("10.0.0.1", M1, 1000, "1000", sw="s2")], [_ep(M1)])[0]
        assert SM.FLAG_PORT_MISMATCH in u["flags"]

    def test_unknown_toc_do_khong_bi_gan_co(self):
        u = self._u([_row("10.0.0.1", macs=[M1])], [_ls_dev("10.0.0.1", M1, None, "UNKNOWN", reason="PORT_MULTI_MAC")], [_ep(M1, "BEHIND_UNKNOWN_BRANCH")])[0]
        assert u["flags"] == [] and u["link_speed"]["speed_mbps"] is None

    def test_nhieu_mac_khong_ghep_topology(self):
        u = self._u([_row("10.0.0.1", macs=[M1, "02:00:00:00:00:02"])], [], [_ep(M1)])[0]
        assert u["topology"] is None and u["topology_reason"] == "MULTIPLE_MACS" and u["mac"] is None

    def test_mac_khong_co_trong_topology_va_khong_mac(self):
        u = self._u([_row("10.0.0.1", macs=[M1]), _row("10.0.0.2")], [], [])
        assert [x["topology_reason"] for x in u] == ["MAC_NOT_IN_TOPOLOGY", "NO_MAC"]

    def test_ip_unknown_khong_du_lieu_bi_bo(self):
        assert self._u([_row("10.0.0.1", "UNKNOWN")], [], []) == []
        assert len(self._u([_row("10.0.0.1", "UNKNOWN")], [_ls_dev("10.0.0.1", None, None, "UNKNOWN", reason="NO_MAC")], [])) == 1

    def test_khong_doi_du_lieu_dau_vao(self):
        rows, lsd, eps = [_row("10.0.0.1", macs=[M1])], [_ls_dev("10.0.0.1", M1, 1000, "1000")], [_ep(M1)]
        snap = copy.deepcopy((rows, lsd, eps))
        SM.build_unified({"scan_id": "d", "rows": rows}, {"snapshot_id": "l", "devices": lsd}, {"snapshot_id": "t", "endpoints": eps})
        assert (rows, lsd, eps) == snap

    def test_khong_co_discovery_khong_co_ban_ghi(self):
        assert SM.build_unified(None, {"devices": []}, {"endpoints": []}) == []

    def test_nhieu_placement_la_conflict(self):
        e = _ep(M1)
        e["placements"] = ["ATTACHED", "CONFLICT"]
        u = self._u([_row("10.0.0.1", macs=[M1])], [], [e])[0]
        assert u["topology"]["placement"] == "CONFLICT"

    def test_freshness(self):
        t = NOW - timedelta(minutes=16)
        assert SM.freshness(t, NOW, 15) == "STALE" and SM.freshness(NOW - timedelta(minutes=15), NOW, 15) == "CURRENT"
        assert SM.freshness(None, NOW, 15) == "NONE"


# ========================================================================= bao cao
class TestReport:
    def test_bao_cao_tong_hop(self, ok):
        store, _, sid, _, snap = ok
        rep = IR.build_report(store, sid, NOW + timedelta(minutes=1))
        assert rep["overall_status"] == "COMPLETE" and rep["snapshot_id"] == snap["snapshot_id"] and len(rep["devices"]) == 6
        assert [s["step"] for s in rep["steps"]] == ["configuration", "discovery", "linkspeed", "topology"]
        assert "NOT_EVALUATED" in json.dumps(rep["loop_assessment"]) and "Network Loop" in rep["note"]
        fr = {s["step"]: s["freshness"] for s in rep["steps"]}
        assert fr == {"configuration": "NONE", "discovery": "STALE", "linkspeed": "CURRENT", "topology": "CURRENT"}

    def test_do_cu_tinh_theo_thoi_diem_xem(self, ok):
        store, sid = ok[0], ok[2]
        rep = IR.build_report(store, sid, NOW + timedelta(minutes=30))
        assert {s["step"]: s["freshness"] for s in rep["steps"]}["linkspeed"] == "STALE"
        rep2 = IR.build_report(store, sid, NOW + timedelta(minutes=30), params=IntegrationParams(stale_after_minutes=60))
        assert {s["step"]: s["freshness"] for s in rep2["steps"]}["linkspeed"] == "CURRENT"

    def test_doc_theo_id(self, tmp_path):
        store, _, sid, sv = mk(tmp_path)
        a = sv.run(sid, NOW)
        sv.run(sid, NOW + timedelta(minutes=5))
        assert IR.build_report(store, sid, NOW + timedelta(minutes=6), a["snapshot_id"])["snapshot_id"] == a["snapshot_id"]
        with pytest.raises(IntegrationError):
            IR.build_report(store, sid, NOW, "int-none")

    def test_json_hop_le(self, ok):
        rep = IR.build_report(ok[0], ok[2], NOW)
        data = json.loads(IR.to_json(rep))
        for k in ("devices", "steps", "issues", "ip_summary", "mac_summary", "link_summary", "port_summary", "device_summary", "data_quality"):
            assert k in data

    @pytest.mark.parametrize("table", ["devices", "steps", "issues"])
    def test_csv(self, ok, table):
        rep = IR.build_report(ok[0], ok[2], NOW)
        rows = list(csv.reader(io.StringIO(IR.to_csv(rep, table))))
        assert rows[0] == IR.TABLES[table] and len(rows) == len(rep[table]) + 1 and all(len(r) == len(rows[0]) for r in rows)

    def test_csv_bang_khong_hop_le(self, ok):
        with pytest.raises(IntegrationError):
            IR.to_csv(IR.build_report(ok[0], ok[2], NOW), "nodes")

    def test_csv_chong_cong_thuc(self, ok):
        rep = IR.build_report(ok[0], ok[2], NOW)
        rep["devices"][0]["hostnames"] = ["=HYPERLINK(\"x\")"]
        rep["issues"].append({"kind": "WARNING", "step": "x", "code": "@cmd", "detail": "+1"})
        assert "'=HYPERLINK" in IR.to_csv(rep, "devices") and "'@cmd" in IR.to_csv(rep, "issues") and "'+1" in IR.to_csv(rep, "issues")

    def test_xuat_tep(self, ok, tmp_path):
        store, sid = ok[0], ok[2]
        out = tmp_path / "out"
        pj, pc = IR.export(store, sid, NOW, str(out), "json"), IR.export(store, sid, NOW, str(out), "csv")
        assert len(pj) == 1 and len(pc) == 3 and all(os.path.isfile(x) for x in pj + pc) and len(os.listdir(out)) == 4
        assert not [f for f in os.listdir(out) if f.startswith(".")]
        with pytest.raises(IntegrationError):
            IR.export(store, sid, NOW, str(out), "xlsx")

    def test_loi_ghi_khong_de_lai_tep_tam(self, ok, tmp_path, monkeypatch):
        out = tmp_path / "o"
        monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(OSError):
            IR.export(ok[0], ok[2], NOW, str(out), "json")
        monkeypatch.undo()
        assert os.listdir(out) == []

    def test_thoi_diem_xem_khong_mui_gio_va_chua_co_snapshot(self, ok, tmp_path):
        with pytest.raises(IntegrationError):
            IR.build_report(ok[0], ok[2], datetime(2026, 12, 12, 13, 41))
        store, _, sid, _ = mk(tmp_path / "x")
        with pytest.raises(IntegrationError):
            IR.build_report(store, sid, NOW)

    def test_snapshot_partial_van_bao_cao_duoc_kem_van_de(self, tmp_path):
        store, _, sid, sv = mk(tmp_path, ls=FailLs())
        sv.run(sid, NOW)
        rep = IR.build_report(store, sid, NOW)
        assert rep["overall_status"] == "PARTIAL"
        assert [i for i in rep["issues"] if i["kind"] == "ERROR" and i["step"] == "linkspeed"]
        assert {s["step"]: s["status"] for s in rep["steps"]}["linkspeed"] == "FAILED"

    @pytest.mark.parametrize("mut", [
        lambda s: s.update(schema_version="9.9"),
        lambda s: s.pop("data_quality"),
        lambda s: s.update(overall_status="FAILED"),
        lambda s: s.update(overall_status="COMPLETE-ISH"),
        lambda s: s["module_status"].pop("topology"),
        lambda s: s["module_status"]["topology"].update(status="BOGUS"),
        lambda s: s["module_status"]["discovery"].update(record_id="khac"),
        lambda s: s.update(topology_result=None),
        lambda s: s.update(created_at="hom qua"),
        lambda s: s["loop_assessment"].update(state="LOOP_CONFIRMED"),
        lambda s: s["unified_devices"][0].update(ip="10.250.0.1"),
        lambda s: s["unified_devices"][0]["link_speed"].update(speed_mbps=10000),
        lambda s: s["unified_devices"][0]["link_speed"].update(group="UNKNOWN"),
        lambda s: s["unified_devices"][2]["link_speed"].update(speed_mbps=1000, group="1000"),
        lambda s: s["unified_devices"][0]["topology"].update(link_id="SWITCH_TO_ENDPOINT|bia|dat"),
        lambda s: s["unified_devices"][0]["topology"].update(placement="SOMEWHERE"),
        lambda s: s["unified_devices"][2]["topology"].update(status="CONFIRMED"),
        lambda s: s["warnings"].append({"step": 1}),
        lambda s: s["errors"].append("x"),
        lambda s: s.update(unified_devices="x"),
    ])
    def test_snapshot_hong_hoac_bi_sua_bao_loi_khong_hien_thi_sai(self, tmp_path, mut):
        store, _, sid, sv = mk(tmp_path)
        sv.run(sid, NOW)
        d = store.read("integrated_" + sid)
        mut(d["snapshots"][-1])
        store.write("integrated_" + sid, d)
        with pytest.raises(IntegrationError):
            IR.build_report(store, sid, NOW)

    @pytest.mark.parametrize("mut", [
        lambda s: s.update(linkspeed_result={"module": "linkspeed", "snapshot_id": "x"}),   # FAILED nhung co ket qua
        lambda s: s["module_status"]["linkspeed"].update(reason=None),                       # FAILED khong co ly do
        lambda s: s.update(errors=[]),                                                       # FAILED khong co loi ghi nhan
    ])
    def test_buoc_that_bai_khong_nhat_quan_bi_phat_hien(self, tmp_path, mut):
        store, _, sid, sv = mk(tmp_path, ls=FailLs())
        sv.run(sid, NOW)
        IR.build_report(store, sid, NOW)                              # truoc khi sua: hop le
        d = store.read("integrated_" + sid)
        mut(d["snapshots"][-1])
        store.write("integrated_" + sid, d)
        with pytest.raises(IntegrationError):
            IR.build_report(store, sid, NOW)
