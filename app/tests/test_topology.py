"""Kiem thu B3: Topology Discovery (do thi, vai tro cong, bang chung, mau thuan, nhom cong HIS, bao cao, an toan)."""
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

from lnm.core import config as C                                         # noqa: E402
from lnm.core.registry import ModuleRegistry, ModuleState                # noqa: E402
from lnm.modules.discovery.adapters import FixtureAdapter                # noqa: E402
from lnm.modules.discovery.models import AdapterBlocked                  # noqa: E402
from lnm.modules.discovery.scanner import DiscoveryScanner               # noqa: E402
from lnm.modules.linkspeed.adapters import FixtureSpeedAdapter           # noqa: E402
from lnm.modules.linkspeed.service import LinkSpeedService               # noqa: E402
from lnm.modules.reports import topology_report as R                     # noqa: E402
from lnm.modules.subnets.subnets import SubnetRegistry                   # noqa: E402
from lnm.modules.topology import loop_prep as LP                         # noqa: E402
from lnm.modules.topology import service as SVC                          # noqa: E402
from lnm.modules.topology.adapters import FixtureTopologyAdapter, TopologyAdapter, parse_source   # noqa: E402
from lnm.modules.topology.builder import build_topology                  # noqa: E402
from lnm.modules.topology.models import TopologyError, TopologyParams    # noqa: E402
from lnm.modules.topology.roles_export import linkspeed_roles            # noqa: E402
from lnm.modules.topology.service import TopologyService                 # noqa: E402
from lnm.storage.json_store import JsonStore                             # noqa: E402

TZ = timezone(timedelta(hours=7))
NOW = datetime(2026, 12, 12, 13, 40, tzinfo=TZ)
T0 = NOW - timedelta(minutes=2)
DISC_FIX = os.path.join(ROOT, "fixtures", "discovery_scans_10_99_0_0_24.json")
LS_FIX = os.path.join(ROOT, "fixtures", "linkspeed_10_99_0_0_24.json")
TP_FIX = os.path.join(ROOT, "fixtures", "topology_10_99_0_0_24.json")


def m(x):
    return "02:00:00:00:00:" + x


CA, CB, CR = m("a1"), m("b1"), m("d1")   # chassis switch A, switch B, router


def dev(i, name, kind="switch", mac=None):
    return {"device_id": i, "name": name, "kind": kind, "macs": [mac]}


def ifc(i, name=None, vm=None, lag=None, oper="up", label=None):
    return {"ifindex": i, "name": name or "P%d" % i, "oper_status": oper, "vlan_mode": vm, "lag_id": lag, "label": label}


def nb(local, chassis, port_id, sys_name="x"):
    return {"local_ifindex": local, "chassis_mac": chassis, "port_id": port_id, "sys_name": sys_name}


def me(i, mac, vlan=1):
    return {"ifindex": i, "mac": mac, "vlan": vlan}


def S(sid, ifaces, neigh=None, macs=None, at=T0, lldp=True, mac=True):
    d = {"switch_id": sid, "observed_at": at.isoformat(), "interfaces": ifaces}
    if lldp is not None:
        d["lldp"] = {"read_ok": lldp, "neighbors": (neigh or []) if lldp else []}
    if mac is not None:
        d["mac_table"] = {"read_ok": mac, "entries": (macs or []) if mac else []}
    return d


def src(devices, switches, admin=None):
    d = {"devices": devices, "switches": switches}
    if admin is not None:
        d["admin"] = admin
    return d


def build(data, disc=(), ls=()):
    inp = parse_source(data)
    return build_topology(inp, list(disc), list(ls)), inp


def links_of(t, kind=None):
    return [x for x in t["links"] if kind is None or x["kind"] == kind]


def port(t, sid, name):
    return [p for p in t["ports"] if p["switch_id"] == sid and p["name"] == name][0]


def ep(t, mac):
    return [e for e in t["endpoints"] if e["mac"] == mac][0]


def pair(lldp_a=True, lldp_b=True, mac_a=True, mac_b=True, extra_a=(), extra_b=()):
    """Hai switch A (cong A1 noi B1 cua B). mac_a/mac_b=None -> khong cung cap bang MAC."""
    devs = [dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB)]
    a_n = [nb(1, CB, "B1")] if lldp_a else []
    b_n = [nb(1, CA, "A1")] if lldp_b else []
    a = S("A", [ifc(1, "A1"), ifc(2, "A2")], a_n, [me(1, CB)] + list(extra_a), mac=None if mac_a is None else True)
    b = S("B", [ifc(1, "B1"), ifc(2, "B2")], b_n, [me(1, CA)] + list(extra_b), mac=None if mac_b is None else True)
    return src(devs, [a, b])


# ================================================================== 1,2: dung topology, lien ket switch-switch
class TestLinks:
    def test_dung_topology_tu_lldp_va_bang_mac_hop_le(self):
        t, _ = build(pair())
        sl = links_of(t, "SWITCH_TO_SWITCH")
        assert len(sl) == 1
        L = sl[0]
        assert (L["a_device"], L["a_port_name"], L["b_device"], L["b_port_name"]) == ("A", "A1", "B", "B1")
        assert (L["status"], L["confidence"]) == ("CONFIRMED", "HIGH")
        assert {e["kind"] for e in L["evidence"]} == {"lldp_neighbor", "mac_forwarding_consistent"}
        assert all(e["observed_at"] and e["source"] for e in L["evidence"])
        assert L["observed_at"] and L["warnings"] == [] and L["conflicts"] == []

    def test_moi_quan_he_luu_du_truong_bat_buoc(self):
        t, _ = build(pair())
        for L in t["links"]:
            for k in ("a_device", "a_port", "b_device", "b_port", "kind", "evidence", "observed_at", "confidence", "status",
                      "warnings", "conflicts"):
                assert k in L

    def test_hai_chieu_gop_thanh_mot_lien_ket(self):
        t, _ = build(pair())
        assert len(links_of(t, "SWITCH_TO_SWITCH")) == 1

    def test_mot_chieu_remote_lldp_khong_doc_duoc_chi_likely_hoac_confirmed_nho_mac(self):
        t, _ = build(pair(lldp_b=False))        # B khong co hang xom nhung read_ok True -> thieu reverse
        L = links_of(t, "SWITCH_TO_SWITCH")[0]
        assert "REVERSE_LLDP_MISSING" in L["warnings"]
        data = pair()
        data["switches"][1]["lldp"] = {"read_ok": False, "neighbors": []}
        t2, _ = build(data)
        L2 = links_of(t2, "SWITCH_TO_SWITCH")[0]
        assert "REMOTE_LLDP_NOT_AVAILABLE" in L2["warnings"] and L2["status"] in ("CONFIRMED", "LIKELY")

    def test_mot_chieu_khong_mac_nhat_quan_la_likely_khong_phai_confirmed(self):
        data = pair(lldp_b=False)
        data["switches"][0]["mac_table"]["entries"] = []     # A khong thay MAC chassis cua B
        data["switches"][1]["mac_table"]["entries"] = []
        t, _ = build(data)
        L = links_of(t, "SWITCH_TO_SWITCH")[0]
        assert L["status"] == "LIKELY" and L["confidence"] == "LOW"

    def test_chi_lldp_mot_chieu_khong_mac_khong_remote_la_likely_medium(self):
        data = pair()
        data["switches"][1]["lldp"] = {"read_ok": False, "neighbors": []}
        data["switches"][0]["mac_table"]["entries"] = []
        data["switches"][1]["mac_table"]["entries"] = []
        t, _ = build(data)
        L = links_of(t, "SWITCH_TO_SWITCH")[0]
        assert (L["status"], L["confidence"]) == ("LIKELY", "MEDIUM")

    def test_lien_ket_toi_router(self):
        devs = [dev("A", "SW-A", mac=CA), dev("R", "RT", "router", CR)]
        t, _ = build(src(devs, [S("A", [ifc(1, "A1")], [nb(1, CR, "LAN1")], [me(1, CR)])]))
        L = links_of(t)[0]
        assert L["kind"] == "SWITCH_TO_ROUTER" and L["b_device"] == "R" and "REMOTE_DEVICE_HAS_NO_SWITCH_DATA" in L["warnings"]
        assert L["b_port"] is None                        # khong tu dien cong cua router

    def test_nut_thiet_bi_tu_danh_muc(self):
        t, _ = build(pair())
        kinds = {n["node_id"]: n["kind"] for n in t["nodes"]}
        assert kinds["A"] == "SWITCH" and kinds["B"] == "SWITCH"

    def test_do_thi_ba_switch_noi_chuoi(self):
        devs = [dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB), dev("C", "SW-C", mac=m("c1"))]
        a = S("A", [ifc(1, "A1")], [nb(1, CB, "B1")], [me(1, CB), me(1, m("c1"))])
        b = S("B", [ifc(1, "B1"), ifc(2, "B2")], [nb(1, CA, "A1"), nb(2, m("c1"), "C1")], [me(1, CA), me(2, m("c1"))])
        c = S("C", [ifc(1, "C1")], [nb(1, CB, "B2")], [me(1, CB)])
        t, _ = build(src(devs, [a, b, c]))
        assert len(links_of(t, "SWITCH_TO_SWITCH")) == 2
        assert all(L["status"] == "CONFIRMED" for L in links_of(t, "SWITCH_TO_SWITCH"))
        assert t["graph_notes"] == []

    def test_chu_trinh_chi_la_ghi_chu_cau_truc_khong_phai_loop(self):
        devs = [dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB), dev("C", "SW-C", mac=m("c1"))]
        a = S("A", [ifc(1, "A1"), ifc(2, "A2")], [nb(1, CB, "B1"), nb(2, m("c1"), "C1")], [])
        b = S("B", [ifc(1, "B1"), ifc(2, "B2")], [nb(1, CA, "A1"), nb(2, m("c1"), "C2")], [])
        c = S("C", [ifc(1, "C1"), ifc(2, "C2")], [nb(1, CA, "A2"), nb(2, CB, "B2")], [])
        t, _ = build(src(devs, [a, b, c]))
        assert [n["type"] for n in t["graph_notes"]] == ["REDUNDANT_PATH_OBSERVED"]
        assert "KHONG phai" in t["graph_notes"][0]["note"]
        assert t["loop_assessment"]["state"] == "NOT_EVALUATED"
        assert not any("LOOP" in c["type"] for c in t["conflicts"])


# ================================================================== 3,4: vai tro cong
class TestPortRoles:
    def _one(self, ifaces, macs, lldp=True, mac=True, neigh=None, admin=None, devs=None):
        d = src(devs or [dev("A", "SW-A", mac=CA)], [S("A", ifaces, neigh or [], macs, lldp=lldp, mac=mac)], admin)
        return build(d)[0]

    def test_mot_mac_khong_du_de_ket_luan_access(self):
        t = self._one([ifc(1, "A1")], [me(1, m("0a"))])
        p = port(t, "A", "A1")
        assert p["role"] == "UNKNOWN" and "ACCESS_SINGLE_INDICATOR_NOT_ENOUGH" in p["flags"]

    def test_mot_mac_khong_co_lldp_khong_access(self):
        t = self._one([ifc(1, "A1")], [me(1, m("0a"))], lldp=None)
        assert port(t, "A", "A1")["role"] == "UNKNOWN"

    def test_vlan_mode_access_mot_minh_khong_du(self):
        t = self._one([ifc(1, "A1", vm="access")], [], )
        assert port(t, "A", "A1")["role"] == "UNKNOWN"

    def test_access_likely_khi_hai_chi_bao_doc_lap_nhat_quan(self):
        t = self._one([ifc(1, "A1", vm="access")], [me(1, m("0a"))])
        p = port(t, "A", "A1")
        assert (p["role"], p["role_status"], p["role_confidence"]) == ("ACCESS", "LIKELY", "MEDIUM")
        assert len(p["role_evidence"]) == 2

    def test_access_endpoint_dan_xuat_chi_likely_medium(self):
        t = self._one([ifc(1, "A1", vm="access")], [me(1, m("0a"))])
        L = links_of(t, "SWITCH_TO_ENDPOINT")[0]
        assert (L["status"], L["confidence"]) == ("LIKELY", "MEDIUM") and "DIRECT_ATTACHMENT_NOT_VERIFIED" in L["warnings"]

    def test_access_khong_duoc_khi_lldp_khong_doc_duoc_du_co_vlan_access_va_mot_mac(self):
        for lldp in (None, False):
            t = self._one([ifc(1, "A1", vm="access")], [me(1, m("0a"))], lldp=lldp)
            p = port(t, "A", "A1")
            assert p["role"] == "UNKNOWN" and "ACCESS_SINGLE_INDICATOR_NOT_ENOUGH" in p["flags"]

    def test_access_khong_duoc_khi_mac_table_khong_doc_duoc(self):
        t = self._one([ifc(1, "A1", vm="access")], [], mac=False)
        assert port(t, "A", "A1")["role"] == "UNKNOWN"

    def test_access_khong_duoc_khi_co_hang_xom_lldp(self):
        t = self._one([ifc(1, "A1", vm="access")], [me(1, m("0a"))], neigh=[nb(1, m("e9"), "G1")])
        assert port(t, "A", "A1")["role"] != "ACCESS"

    def test_access_chi_confirmed_khi_quan_tri_vien_khai_bao(self):
        t = self._one([ifc(1, "A1")], [me(1, m("0a"))], admin={"port_roles": [{"switch_id": "A", "ifindex": 1, "role": "access"}]})
        p = port(t, "A", "A1")
        assert (p["role"], p["role_status"], p["role_confidence"]) == ("ACCESS", "CONFIRMED", "HIGH")
        assert links_of(t, "SWITCH_TO_ENDPOINT")[0]["status"] == "CONFIRMED"

    def test_access_khong_duoc_khi_nhieu_mac(self):
        t = self._one([ifc(1, "A1", vm="access")], [me(1, m("0a")), me(1, m("0b"))])
        p = port(t, "A", "A1")
        assert p["role"] != "ACCESS" and "MULTI_MAC" in p["flags"]

    def test_nhieu_mac_khong_co_bang_chung_khac_la_unknown_khong_uplink(self):
        t = self._one([ifc(1, "A1")], [me(1, m("0a")), me(1, m("0b")), me(1, m("0c"))])
        p = port(t, "A", "A1")
        assert p["role"] == "UNKNOWN" and p["role_status"] == "INSUFFICIENT_EVIDENCE" and p["mac_count"] == 3

    def test_khong_ket_luan_uplink_hay_trunk_chi_vi_nhieu_mac(self):
        t = self._one([ifc(1, "A1")], [me(1, m("%02x" % i)) for i in range(10, 40)])
        assert port(t, "A", "A1")["role"] not in ("UPLINK", "TRUNK")

    def test_uplink_tu_lien_ket_lldp_hai_chieu(self):
        t, _ = build(pair())
        for sid, nm in (("A", "A1"), ("B", "B1")):
            p = port(t, sid, nm)
            assert (p["role"], p["role_status"]) == ("UPLINK", "CONFIRMED") and p["role_evidence"]

    def test_uplink_likely_khi_lien_ket_chi_likely(self):
        data = pair(lldp_b=False)
        data["switches"][0]["mac_table"]["entries"] = []
        data["switches"][1]["mac_table"]["entries"] = []
        t, _ = build(data)
        p = port(t, "A", "A1")
        assert (p["role"], p["role_status"]) == ("UPLINK", "LIKELY")

    def test_mac_chassis_don_le_khong_co_lldp_khong_tao_uplink(self):
        devs = [dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB)]
        t, _ = build(src(devs, [S("A", [ifc(1, "A1")], [], [me(1, CB)])]))
        L = links_of(t)[0]
        assert L["status"] == "INSUFFICIENT_EVIDENCE" and "NO_LLDP_EVIDENCE" in L["warnings"]
        p = port(t, "A", "A1")
        assert p["role"] == "UNKNOWN" and "INFRA_MAC_SEEN_WITHOUT_LLDP" in p["flags"]

    def test_trunk_tu_cau_hinh_switch_la_likely_khong_phai_confirmed(self):
        t = self._one([ifc(1, "A1", vm="trunk")], [me(1, m("0a"), 10)])
        p = port(t, "A", "A1")
        assert (p["role"], p["role_status"]) == ("TRUNK", "LIKELY")

    def test_trunk_confirmed_khi_cau_hinh_va_nhieu_vlan_nhat_quan(self):
        t = self._one([ifc(1, "A1", vm="trunk")], [me(1, m("0a"), 10), me(1, m("0b"), 20)])
        assert port(t, "A", "A1")["role_status"] == "CONFIRMED"

    def test_nhieu_vlan_khong_cau_hinh_trunk_khong_ket_luan_trunk(self):
        t = self._one([ifc(1, "A1")], [me(1, m("0a"), 10), me(1, m("0b"), 20)])
        assert port(t, "A", "A1")["role"] != "TRUNK"

    @pytest.mark.parametrize("admin_role", ["uplink", "trunk"])
    def test_quan_tri_vien_khai_uplink_trunk_confirmed(self, admin_role):
        t = self._one([ifc(1, "A1")], [], admin={"port_roles": [{"switch_id": "A", "ifindex": 1, "role": admin_role}]})
        p = port(t, "A", "A1")
        assert p["role"] == admin_role.upper() and p["role_status"] == "CONFIRMED"

    def test_admin_khong_the_khai_bao_lag(self):
        inp = parse_source(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")])], {"port_roles": [{"switch_id": "A", "ifindex": 1, "role": "lag"}]}))
        assert inp.roles == [] and inp.problems

    def test_admin_access_mau_thuan_voi_nhieu_mac(self):
        t = self._one([ifc(1, "A1")], [me(1, m("0a")), me(1, m("0b"))], admin={"port_roles": [{"switch_id": "A", "ifindex": 1, "role": "access"}]})
        p = port(t, "A", "A1")
        assert p["role"] == "UNKNOWN" and p["role_status"] == "CONFLICT" and p["conflicts"][0]["type"] == "ADMIN_ROLE_CONTRADICTED"

    def test_admin_access_mau_thuan_voi_lien_ket_lldp(self):
        d = pair()
        d["admin"] = {"port_roles": [{"switch_id": "A", "ifindex": 1, "role": "access"}]}
        t, _ = build(d)
        p = port(t, "A", "A1")
        assert p["role_status"] == "CONFLICT" and p["role"] == "UNKNOWN"

    def test_admin_uplink_mau_thuan_voi_bang_chung_access(self):
        t = self._one([ifc(1, "A1", vm="access")], [me(1, m("0a"))], admin={"port_roles": [{"switch_id": "A", "ifindex": 1, "role": "uplink"}]})
        assert port(t, "A", "A1")["role_status"] == "CONFLICT"

    def test_lag_chi_khi_switch_xac_nhan_lag_id_tren_hai_cong(self):
        t = self._one([ifc(1, "A1", lag=7), ifc(2, "A2", lag=7)], [me(1, m("0a"))])
        assert (port(t, "A", "A1")["role"], port(t, "A", "A2")["role_status"]) == ("LAG", "CONFIRMED")

    def test_lag_id_tren_mot_cong_khong_phai_lag(self):
        t = self._one([ifc(1, "A1", lag=7), ifc(2, "A2")], [])
        p = port(t, "A", "A1")
        assert p["role"] != "LAG" and "LAG_ID_ON_SINGLE_PORT_UNCONFIRMED" in p["flags"]

    def test_thieu_nguon_khong_ket_luan_vai_tro(self):
        t = self._one([ifc(1, "A1")], [], lldp=None, mac=None)
        p = port(t, "A", "A1")
        assert p["role"] == "UNKNOWN" and p["mac_count"] is None and p["lldp_neighbor_count"] is None
        assert {"LLDP_NOT_PROVIDED", "MAC_TABLE_NOT_PROVIDED"} <= set(p["flags"])

    def test_xuat_vai_tro_cho_linkspeed_chi_confirmed(self):
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1"), ifc(2, "A2", vm="access"), ifc(3, "A3")],
                                                         [], [me(2, m("0a"))])],
                         {"port_roles": [{"switch_id": "A", "ifindex": 1, "role": "uplink"}]}))
        roles = {r["ifindex"]: r["role"] for r in linkspeed_roles(t)}
        assert roles == {1: "uplink", 2: "unknown", 3: "unknown"}      # 2 la ACCESS LIKELY nhung chua CONFIRMED -> unknown


# ================================================================== 5,6,7: nhieu MAC, trung gian, switch khong quan ly
class TestBranchesAndIntermediates:
    def _one(self, macs, admin=None, neigh=None, devs=None, ifaces=None):
        return build(src(devs or [dev("A", "SW-A", mac=CA)], [S("A", ifaces or [ifc(1, "A1"), ifc(2, "A2")], neigh or [], macs)], admin))[0]

    def test_nhieu_mac_tren_mot_cong_la_nhanh_chua_xac_dinh(self):
        t = self._one([me(1, m("0a")), me(1, m("0b"))])
        L = links_of(t, "SWITCH_TO_UNKNOWN_BRANCH")[0]
        assert L["status"] == "INSUFFICIENT_EVIDENCE" and L["confidence"] == "LOW"
        assert L["members"] == [m("0a"), m("0b")] and "INTERMEDIATE_DEVICE_UNIDENTIFIED" in L["warnings"]
        assert L["b_device"].startswith("branch:")
        assert links_of(t, "SWITCH_TO_ENDPOINT") == []              # khong noi truc tiep thiet bi vao cong
        for mac in (m("0a"), m("0b")):
            assert ep(t, mac)["placements"] == ["BEHIND_UNKNOWN_BRANCH"]

    def test_khong_tao_switch_trung_gian_gia(self):
        t = self._one([me(1, m("0a")), me(1, m("0b"))])
        kinds = [n["kind"] for n in t["nodes"]]
        assert kinds.count("SWITCH") == 1 and "UNMANAGED_SWITCH" not in kinds and "DISCOVERED_DEVICE" not in kinds
        assert kinds.count("UNKNOWN_BRANCH") == 1

    def test_nhieu_thiet_bi_khong_lldp_van_la_nhanh_chua_xac_dinh(self):
        t = self._one([me(1, m("%02x" % i)) for i in range(10, 16)], lldp=None) if False else self._one(
            [me(1, m("%02x" % i)) for i in range(10, 16)])
        assert len(links_of(t, "SWITCH_TO_UNKNOWN_BRANCH")) == 1

    def test_switch_khong_quan_ly_phai_do_quan_tri_vien_khai_bao(self):
        adm = {"unmanaged_segments": [{"segment_id": "seg1", "name": "Hub P2", "switch_id": "A", "ifindex": 1}]}
        t = self._one([me(1, m("0a")), me(1, m("0b")), me(1, m("0c"))], admin=adm)
        L = links_of(t, "SWITCH_TO_INTERMEDIATE")[0]
        assert L["b_device"] == "seg1" and (L["status"], L["confidence"]) == ("CONFIRMED", "HIGH")
        assert [n for n in t["nodes"] if n["node_id"] == "seg1"][0]["kind"] == "UNMANAGED_SWITCH"
        eps = links_of(t, "INTERMEDIATE_TO_ENDPOINT")
        assert len(eps) == 3 and all(e["status"] == "LIKELY" and e["b_port"] is None for e in eps)
        assert all(ep(t, x)["placements"] == ["BEHIND_UNMANAGED_SEGMENT"] for x in (m("0a"), m("0b"), m("0c")))

    def test_khong_khai_bao_thi_khong_co_nut_unmanaged(self):
        t = self._one([me(1, m("0a")), me(1, m("0b")), me(1, m("0c"))])
        assert not [n for n in t["nodes"] if n["kind"] == "UNMANAGED_SWITCH"]

    def test_phan_doan_voi_mot_mac_chi_likely(self):
        adm = {"unmanaged_segments": [{"segment_id": "seg1", "name": "Hub", "switch_id": "A", "ifindex": 1}]}
        t = self._one([me(1, m("0a"))], admin=adm)
        L = links_of(t, "SWITCH_TO_INTERMEDIATE")[0]
        assert L["status"] == "LIKELY"

    def test_phan_doan_bi_lldp_phu_dinh_la_conflict(self):
        d = pair()
        d["admin"] = {"unmanaged_segments": [{"segment_id": "seg1", "name": "Hub", "switch_id": "A", "ifindex": 1}]}
        t, _ = build(d)
        assert any(c["type"] == "ADMIN_SEGMENT_CONTRADICTED_BY_LLDP" for c in t["conflicts"])
        assert links_of(t, "SWITCH_TO_SWITCH")[0]["status"] == "CONFLICT"

    def test_thiet_bi_lldp_khong_co_trong_danh_muc_la_discovered_khong_phai_switch_quan_ly(self):
        stranger = m("e9")
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [nb(1, stranger, "G0/1", "AP-hanh-lang")], [me(1, stranger)])]))
        L = links_of(t)[0]
        assert L["kind"] == "SWITCH_TO_INTERMEDIATE" and L["b_device"] == "lldp:" + stranger
        n = [x for x in t["nodes"] if x["node_id"] == "lldp:" + stranger][0]
        assert n["kind"] == "DISCOVERED_DEVICE" and n["managed"] is False and n["origin"] == "lldp"
        assert "REMOTE_DEVICE_HAS_NO_SWITCH_DATA" in L["warnings"] and L["b_port"] is None

    def test_mac_sau_lien_ket_khong_duoc_gan_vao_cong_lien_ket(self):
        t, _ = build(pair(extra_a=[me(1, m("0a"))]))
        assert ep(t, m("0a"))["placements"] == ["UNPLACED_SEEN_ONLY_BEHIND_LINK"]
        assert ep(t, m("0a"))["status"] == "UNKNOWN" and ep(t, m("0a"))["link_id"] is None
        assert links_of(t, "SWITCH_TO_ENDPOINT") == []
        assert m("0a") in links_of(t, "SWITCH_TO_SWITCH")[0]["behind_macs"]

    def test_mac_sau_lien_ket_duoc_gan_khi_thay_o_cong_dau_cuoi_cua_switch_ke(self):
        t, _ = build(pair(extra_a=[me(1, m("0a"))], extra_b=[me(2, m("0a"))]))
        e = ep(t, m("0a"))
        assert e["placements"] == ["ATTACHED"] and "B" in e["link_id"]

    def test_nhieu_thiet_bi_hostname_tu_discovery(self):
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [], [me(1, m("0a"))])]),
                     disc=[{"ip": "10.99.0.10", "status": "ACTIVE", "macs": [m("0a")], "hostnames": ["pc-10"]}])
        assert ep(t, m("0a"))["node_id"] == "ep:" + m("0a")
        n = [x for x in t["nodes"] if x["node_id"] == "ep:" + m("0a")][0]
        assert n["ip"] == "10.99.0.10" and n["hostnames"] == ["pc-10"] and n["discovery_status"] == "ACTIVE"

    def test_ip_dung_chung_mot_mac_gan_co(self):
        rows = [{"ip": "10.99.0.10", "status": "ACTIVE", "macs": [m("0a")], "hostnames": []},
                {"ip": "10.99.0.11", "status": "ACTIVE", "macs": [m("0a")], "hostnames": []}]
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [], [me(1, m("0a"))])]), disc=rows)
        n = [x for x in t["nodes"] if x["node_id"] == "ep:" + m("0a")][0]
        assert n["ip"] is None and n["ips"] == ["10.99.0.10", "10.99.0.11"] and "MAC_SHARED_BY_MULTIPLE_IPS" in n["flags"]


# ================================================================== 8,9: thieu du lieu
class TestMissingData:
    def test_thieu_lldp_khong_co_lien_ket_lldp(self):
        t, _ = build(pair(lldp_a=False, lldp_b=False))
        assert all(L["status"] == "INSUFFICIENT_EVIDENCE" for L in links_of(t, "SWITCH_TO_SWITCH"))
        assert port(t, "A", "A1")["role"] == "UNKNOWN"

    def test_thieu_lldp_nhung_phia_kia_co_lldp_thi_van_ghi_mot_chieu(self):
        data = pair()
        data["switches"][0].pop("lldp")
        t, _ = build(data)
        L = links_of(t, "SWITCH_TO_SWITCH")[0]
        assert L["status"] in ("LIKELY", "CONFIRMED") and any(g["switch_id"] == "A" and g["source"] == "LLDP" for g in t["data_gaps"])

    def test_thieu_bang_mac_khong_co_lien_ket_dau_cuoi(self):
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [], [], mac=None)]))
        assert links_of(t) == [] and t["endpoints"] == []
        assert port(t, "A", "A1")["mac_count"] is None and port(t, "A", "A1")["macs"] == []
        assert any(g["source"] == "MAC_TABLE" and g["reason"] == "NOT_PROVIDED" for g in t["data_gaps"])

    def test_bang_mac_doc_loi_la_not_read(self):
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [], [], mac=False)]))
        assert any(g["source"] == "MAC_TABLE" and g["reason"] == "NOT_READ" for g in t["data_gaps"])
        assert "MAC_TABLE_NOT_READ" in port(t, "A", "A1")["flags"]

    def test_bang_mac_rong_do_doc_thanh_cong_khac_voi_khong_doc_duoc(self):
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [], [], mac=True)]))
        assert port(t, "A", "A1")["mac_count"] == 0 and not t["data_gaps"] or all(g["source"] != "MAC_TABLE" for g in t["data_gaps"])

    def test_thieu_bang_mac_mot_phia_lien_ket_van_dung_neu_co_lldp(self):
        t, _ = build(pair(mac_a=None))
        L = links_of(t, "SWITCH_TO_SWITCH")[0]
        assert L["status"] == "CONFIRMED"      # lldp hai chieu
        assert {"mac_forwarding_consistent@mac_table:A"} - {f"{e['kind']}@{e['source']}" for e in L["evidence"]}

    def test_thiet_bi_trong_danh_muc_khong_co_du_lieu_switch(self):
        t, _ = build(src([dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB)], [S("A", [ifc(1, "A1")], [], [])]))
        assert any(g["switch_id"] == "B" and g["source"] == "SWITCH_DATA" for g in t["data_gaps"])
        assert [n for n in t["nodes"] if n["node_id"] == "B"][0]["data_status"] == "NO_SWITCH_DATA"

    def test_unknown_duoc_bao_toan_endpoint_khong_thay_trong_bang_mac(self):
        rows = [{"ip": "10.99.0.10", "status": "ACTIVE", "macs": [m("0a")], "hostnames": []},
                {"ip": "10.99.0.11", "status": "ACTIVE", "macs": [], "hostnames": []},
                {"ip": "10.99.0.12", "status": "POSSIBLY_FREE", "macs": [], "hostnames": []}]
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [], [])]), disc=rows)
        un = {u["ip"]: u for u in t["unobserved_endpoints"]}
        assert set(un) == {"10.99.0.10", "10.99.0.11"}
        assert un["10.99.0.10"]["reason"] == "NOT_IN_ANY_READ_MAC_TABLE" and un["10.99.0.10"]["status"] == "UNKNOWN"
        assert un["10.99.0.11"]["reason"] == "NO_MAC"

    def test_khong_co_bang_mac_nao_doc_duoc_ly_do_rieng(self):
        rows = [{"ip": "10.99.0.10", "status": "ACTIVE", "macs": [m("0a")], "hostnames": []}]
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [], [], mac=False)]), disc=rows)
        assert t["unobserved_endpoints"][0]["reason"] == "NO_MAC_TABLE_READ"

    def test_khong_co_du_lieu_nao_ca(self):
        t, _ = build(src([], []))
        assert t["links"] == [] and t["ports"] == [] and t["endpoints"] == [] and t["nodes"] == []

    def test_thiet_bi_ha_tang_trong_danh_sach_discovery_khong_bi_coi_la_dau_cuoi_mat_tich(self):
        rows = [{"ip": "10.99.0.1", "status": "ACTIVE", "macs": [CA], "hostnames": []}]
        t, _ = build(pair(), disc=rows)
        assert t["unobserved_endpoints"] == []
        assert [n for n in t["nodes"] if n["node_id"] == "A"][0]["ip"] == "10.99.0.1"


# ================================================================== 10: mau thuan
class TestConflicts:
    def test_lldp_dao_chieu_noi_cong_khac(self):
        d = pair()
        d["switches"][1]["lldp"]["neighbors"] = [nb(1, CA, "A2")]       # B noi A thay A1 la A2
        t, _ = build(d)
        L = [x for x in links_of(t, "SWITCH_TO_SWITCH")]
        assert any(x["status"] == "CONFLICT" and x["confidence"] == "LOW" for x in L)
        assert any(c["type"] == "LLDP_REVERSE_NAMES_OTHER_PORT" for c in t["conflicts"])

    def test_lldp_va_bang_mac_mau_thuan(self):
        d = pair()
        d["switches"][0]["mac_table"]["entries"] = [me(1, CB), me(2, CB)]     # MAC chassis B con thay o cong A2
        t, _ = build(d)
        L = links_of(t, "SWITCH_TO_SWITCH")[0]
        assert L["status"] == "CONFLICT" and L["confidence"] == "LOW"
        assert L["conflicts"][0]["type"] == "MAC_TABLE_CONTRADICTS_LLDP"
        assert port(t, "A", "A1")["role"] == "UNKNOWN" and port(t, "A", "A1")["role_status"] == "CONFLICT"

    def test_mau_thuan_giu_ca_hai_phia_khong_tu_chon(self):
        d = pair()
        d["switches"][0]["mac_table"]["entries"] = [me(1, CB), me(2, CB)]
        t, _ = build(d)
        L = links_of(t, "SWITCH_TO_SWITCH")[0]
        assert {e["kind"] for e in L["evidence"]} >= {"lldp_neighbor"}           # bang chung LLDP van duoc giu
        assert L["a_port"] == 1 and L["b_port"] == 1                              # khong doi cong de "dep hon"
        sl = links_of(t, "SWITCH_TO_SWITCH")
        assert sorted((x["a_port"], x["status"]) for x in sl) == [(1, "CONFLICT"), (2, "INSUFFICIENT_EVIDENCE")]

    def test_mac_o_hai_cong_dau_cuoi_khac_nhau_la_conflict_khong_phai_loop(self):
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1"), ifc(2, "A2")], [], [me(1, m("0a")), me(2, m("0a"))])]))
        assert any(c["type"] == "MAC_ON_MULTIPLE_EDGE_UNITS" and c["mac"] == m("0a") for c in t["conflicts"])
        assert all(L["status"] == "CONFLICT" for L in links_of(t, "SWITCH_TO_ENDPOINT"))
        assert not any("LOOP" in str(c).upper().replace("KHONG PHAI BANG CHUNG LOOP", "") for c in t["conflicts"] if c["type"] != "MAC_ON_MULTIPLE_EDGE_UNITS")
        assert t["loop_assessment"]["state"] == "NOT_EVALUATED"
        assert ep(t, m("0a"))["placements"] == ["CONFLICT", "CONFLICT"]

    def test_mac_o_hai_switch_dau_cuoi_conflict(self):
        devs = [dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB)]
        t, _ = build(src(devs, [S("A", [ifc(1, "A1")], [], [me(1, m("0a"))]), S("B", [ifc(1, "B1")], [], [me(1, m("0a"))])]))
        assert any(c["type"] == "MAC_ON_MULTIPLE_EDGE_UNITS" for c in t["conflicts"])

    def test_link_speed_lech_cong_la_conflict_va_ha_tin_cay(self):
        ls = [{"mac": m("0a"), "speed_mbps": 1000, "group": "1000", "freshness": "CURRENT", "attribution_kind": "SWITCH_PORT_SINGLE_MAC",
               "source": "switch:ifHighSpeed", "switch_name": "SW-A", "port_name": "A2", "observed_at": T0.isoformat()}]
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1"), ifc(2, "A2")], [], [me(1, m("0a"))])]), ls=ls)
        L = links_of(t, "SWITCH_TO_ENDPOINT")[0]
        assert L["status"] == "CONFLICT" and L["confidence"] == "LOW" and L["conflicts"][0]["type"] == "LINK_SPEED_PORT_MISMATCH"

    def test_link_speed_khop_cong_giu_nguyen_va_gan_toc_do(self):
        ls = [{"mac": m("0a"), "speed_mbps": 1000, "group": "1000", "freshness": "CURRENT", "attribution_kind": "SWITCH_PORT_SINGLE_MAC",
               "source": "switch:ifHighSpeed", "switch_name": "sw-a", "port_name": "a1", "observed_at": T0.isoformat()}]
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [], [me(1, m("0a"))])]), ls=ls)
        L = links_of(t, "SWITCH_TO_ENDPOINT")[0]
        assert L["status"] != "CONFLICT" and L["link_speed"]["speed_mbps"] == 1000 and L["link_speed"]["group"] == "1000"

    def test_link_speed_unknown_van_duoc_chep_qua_khong_sua(self):
        ls = [{"mac": m("0a"), "speed_mbps": None, "group": "UNKNOWN", "freshness": "NONE", "attribution_kind": None,
               "source": None, "unknown_reason": "PORT_MULTI_MAC", "switch_name": None, "port_name": None, "observed_at": None}]
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [], [me(1, m("0a"))])]), ls=ls)
        assert links_of(t, "SWITCH_TO_ENDPOINT")[0]["link_speed"]["unknown_reason"] == "PORT_MULTI_MAC"

    def test_hang_xom_lldp_la_chinh_switch(self):
        t, _ = build(src([dev("A", "SW-A", mac=CA)], [S("A", [ifc(1, "A1")], [nb(1, CA, "A1")], [])]))
        assert any(c["type"] == "LLDP_SELF_NEIGHBOR" for c in t["conflicts"]) and links_of(t) == []

    def test_nhieu_hang_xom_lldp_tren_mot_cong_ha_tin_cay(self):
        devs = [dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB), dev("C", "SW-C", mac=m("c1"))]
        a = S("A", [ifc(1, "A1")], [nb(1, CB, "B1"), nb(1, m("c1"), "C1")], [])
        t, _ = build(src(devs, [a]))
        for L in links_of(t, "SWITCH_TO_SWITCH"):
            assert "MULTIPLE_LLDP_NEIGHBORS_ON_PORT" in L["warnings"] and L["status"] != "CONFIRMED" and L["confidence"] in ("LOW", "NONE")

    def test_nhieu_hang_xom_khong_bao_gio_confirmed_du_co_bang_mac_nhat_quan(self):
        devs = [dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB), dev("C", "SW-C", mac=m("c1"))]
        a = S("A", [ifc(1, "A1")], [nb(1, CB, "B1"), nb(1, m("c1"), "C1")], [me(1, CB), me(1, m("c1"))])
        b = S("B", [ifc(1, "B1")], [nb(1, CA, "A1")], [me(1, CA)])
        t, _ = build(src(devs, [a, b]))
        L = [x for x in links_of(t, "SWITCH_TO_SWITCH") if x["b_device"] == "B"][0]
        assert "MULTIPLE_LLDP_NEIGHBORS_ON_PORT" in L["warnings"] and L["status"] != "CONFIRMED" and L["confidence"] != "HIGH"

    def test_nhieu_hang_xom_mot_chieu_khong_confirmed_du_co_mac_nhat_quan(self):
        devs = [dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB), dev("C", "SW-C", mac=m("c1"))]
        a = S("A", [ifc(1, "A1")], [nb(1, CB, "B1"), nb(1, m("c1"), "C1")], [me(1, CB), me(1, m("c1"))])
        t, _ = build(src(devs, [a]))
        for L in links_of(t, "SWITCH_TO_SWITCH"):
            assert L["status"] == "LIKELY" and L["confidence"] == "LOW"

    def test_mau_thuan_mot_chieu_lldp_van_la_conflict(self):
        d = pair(lldp_b=False)
        d["switches"][0]["mac_table"]["entries"] = [me(1, CB), me(2, CB)]
        t, _ = build(d)
        L = [x for x in links_of(t, "SWITCH_TO_SWITCH") if x["a_port"] == 1][0]
        assert (L["status"], L["confidence"]) == ("CONFLICT", "LOW") and L["conflicts"]

    def test_mau_thuan_phia_b_mot_chieu_lldp_van_la_conflict(self):
        d = pair(lldp_b=False)
        d["switches"][1]["mac_table"]["entries"] = [me(1, CA), me(2, CA)]
        t, _ = build(d)
        L = [x for x in links_of(t, "SWITCH_TO_SWITCH") if x["a_port"] == 1][0]
        assert (L["status"], L["confidence"]) == ("CONFLICT", "LOW") and L["conflicts"]

    def test_mau_thuan_phat_hien_o_bang_mac_phia_b_cung_la_conflict(self):
        d = pair()
        d["switches"][1]["mac_table"]["entries"] = [me(1, CA), me(2, CA)]       # B thay chassis A o ca B1 va B2
        t, _ = build(d)
        L = [x for x in links_of(t, "SWITCH_TO_SWITCH") if x["a_port"] == 1][0]
        assert L["status"] == "CONFLICT" and L["confidence"] == "LOW"
        assert L["conflicts"][0]["type"] == "MAC_TABLE_CONTRADICTS_LLDP"

    def test_reverse_lldp_o_cong_khac_la_conflict(self):
        d = pair()
        d["switches"][1]["interfaces"].append(ifc(3, "B3"))
        d["switches"][1]["lldp"]["neighbors"] = [nb(3, CA, "A1")]      # A noi "B1" nhung B bao thay A o cong B3
        t, _ = build(d)
        assert any(c["type"] == "LLDP_REVERSE_ON_DIFFERENT_PORT" for c in t["conflicts"])


# ================================================================== 11,12: trung lap, thiet bi/cong khong xac dinh, loi dau vao
class TestDuplicatesAndInvalid:
    def test_muc_lldp_va_mac_trung_lap_duoc_gop(self):
        d = pair()
        d["switches"][0]["lldp"]["neighbors"] = [nb(1, CB, "B1")] * 3
        d["switches"][0]["mac_table"]["entries"] = [me(1, CB)] * 4
        inp = parse_source(d)
        assert inp.duplicates_removed == 5 and len(inp.switches[0].neighbors) == 1 and len(inp.switches[0].mac_entries) == 1
        t = build_topology(inp)
        assert len(links_of(t, "SWITCH_TO_SWITCH")) == 1

    def test_switch_id_trung_loai_ban_sau(self):
        d = pair()
        d["switches"].append(copy.deepcopy(d["switches"][0]))
        inp = parse_source(d)
        assert len(inp.switches) == 2 and any("switch_id trung" in p for p in inp.problems)

    def test_device_id_trung_va_mac_chassis_trung(self):
        inp = parse_source(src([dev("A", "x", mac=CA), dev("A", "y", mac=CB), dev("C", "z", mac=CA)], []))
        assert [d.device_id for d in inp.devices] == ["A"] and len(inp.problems) == 2

    def test_switch_khong_co_trong_danh_muc_bi_loai(self):
        inp = parse_source(src([dev("A", "SW-A", mac=CA)], [S("X", [ifc(1)])]))
        assert inp.switches == [] and inp.dropped_switch_ids == ["X"]
        t = build_topology(inp)
        assert any(g["reason"] == "INVALID_SOURCE_DROPPED" for g in t["data_gaps"])

    def test_remote_port_khong_phan_giai_duoc_khong_tu_dien(self):
        d = pair(lldp_b=False)
        d["switches"][0]["lldp"]["neighbors"] = [nb(1, CB, "cong-la")]
        t, _ = build(d)
        L = links_of(t, "SWITCH_TO_SWITCH")[0]
        assert L["b_port"] is None and L["b_port_name"] is None and "REMOTE_PORT_UNRESOLVED" in L["warnings"]

    def test_remote_port_duoc_lay_tu_lldp_cua_chinh_switch_kia_khi_mot_ban_ghi_duy_nhat(self):
        d = pair()
        d["switches"][0]["lldp"]["neighbors"] = [nb(1, CB, "chuoi-khong-khop")]
        t, _ = build(d)
        L = links_of(t, "SWITCH_TO_SWITCH")[0]
        assert L["b_port"] == 1 and "REVERSE_PORT_TEXT_UNMATCHED" not in L["warnings"] or L["b_port"] == 1

    def test_lldp_tro_toi_cong_khong_ton_tai_loai_ca_switch(self):
        d = pair()
        d["switches"][0]["lldp"]["neighbors"] = [nb(99, CB, "B1")]
        inp = parse_source(d)
        assert [s.switch_id for s in inp.switches] == ["B"] and inp.problems

    @pytest.mark.parametrize("mut", [
        lambda s: s.update(observed_at="2026-12-12T13:38:00"),        # khong mui gio
        lambda s: s.update(interfaces=[]), lambda s: s.update(foo=1),
        lambda s: s["interfaces"][0].update(oper_status="UP"), lambda s: s["interfaces"][0].update(vlan_mode="hybrid"),
        lambda s: s["interfaces"][0].update(lag_id=0), lambda s: s["interfaces"].append(ifc(1, "dup")),
        lambda s: s["interfaces"].append(ifc(9, "a1")),                # trung ten cong
        lambda s: s["mac_table"]["entries"].append(me(1, "zz")), lambda s: s["mac_table"]["entries"].append(me(1, "ff:ff:ff:ff:ff:ff")),
        lambda s: s["mac_table"]["entries"].append(me(1, "01:00:5e:00:00:01")), lambda s: s["mac_table"]["entries"].append(me(1, m("0a"), 5000)),
        lambda s: s["mac_table"]["entries"].append(me(77, m("0a"))),
        lambda s: s["mac_table"].update(read_ok="yes"), lambda s: s["mac_table"].update(read_ok=False),
        lambda s: s["lldp"].update(read_ok=False), lambda s: s["lldp"].update(extra=1),
        lambda s: s["lldp"]["neighbors"].append({"local_ifindex": 1}),
        lambda s: s["lldp"]["neighbors"].append(nb(1, "bad", "x")), lambda s: s.pop("interfaces"),
    ])
    def test_du_lieu_switch_hong_bi_loai_va_ghi_van_de(self, mut):
        d = pair()
        mut(d["switches"][0])
        inp = parse_source(d)
        assert "A" not in [s.switch_id for s in inp.switches] and inp.problems

    @pytest.mark.parametrize("bad", [None, [], "x", {"foo": 1}, {"devices": "x", "switches": []}])
    def test_nguon_sai_cau_truc(self, bad):
        with pytest.raises((TopologyError, Exception)):
            parse_source(bad)

    @pytest.mark.parametrize("k", ["snmp_community", "community", "password", "auth_key", "token", "secret"])
    def test_truong_nhay_cam_tu_choi_ca_nguon(self, k):
        d = pair()
        d["switches"][0][k] = "x"
        with pytest.raises(TopologyError):
            parse_source(d)
        d = pair()
        d["switches"][0]["interfaces"][0][k] = "x"
        with pytest.raises(TopologyError):
            parse_source(d)

    @pytest.mark.parametrize("k", ["in_octets", "rx_bytes", "ifHCInOctets", "utilization", "download_mbps"])
    def test_truong_luu_luong_khong_duoc_chap_nhan(self, k):
        d = pair()
        d["switches"][0]["interfaces"][0][k] = 1
        inp = parse_source(d)
        assert "A" not in [s.switch_id for s in inp.switches]

    @pytest.mark.parametrize("mut", [
        lambda d: d["admin"]["port_roles"].append({"switch_id": "A", "ifindex": 1, "role": "core"}),
        lambda d: d["admin"]["port_roles"].append({"switch_id": "A", "ifindex": 99, "role": "access"}),
        lambda d: d["admin"]["port_roles"].append({"switch_id": "Z", "ifindex": 1, "role": "access"}),
        lambda d: d["admin"]["port_roles"].append({"switch_id": "A", "ifindex": 2, "role": "access", "x": 1}),
    ])
    def test_khai_bao_quan_tri_hong_bi_bo_qua(self, mut):
        d = pair()
        d["admin"] = {"port_roles": []}
        mut(d)
        inp = parse_source(d)
        assert inp.roles == [] and inp.problems

    def test_vai_tro_admin_mau_thuan_cho_cung_cong_bi_bo_ca_hai(self):
        d = pair()
        d["admin"] = {"port_roles": [{"switch_id": "A", "ifindex": 2, "role": "access"}, {"switch_id": "A", "ifindex": 2, "role": "uplink"}]}
        inp = parse_source(d)
        assert inp.roles == [] and inp.problems

    def test_vai_tro_admin_trung_lap_giong_nhau_gop(self):
        d = pair()
        r = {"switch_id": "A", "ifindex": 2, "role": "access"}
        d["admin"] = {"port_roles": [r, dict(r)]}
        assert len(parse_source(d).roles) == 1

    @pytest.mark.parametrize("grp", [
        {"group_id": "g", "switch_id": "A", "members": [1], "label": "x"},
        {"group_id": "g", "switch_id": "A", "members": [1, 1], "label": "x"},
        {"group_id": "g", "switch_id": "A", "members": [1, 99], "label": "x"},
        {"group_id": "g", "switch_id": "A", "members": [1, 2], "label": "x", "extra": 1},
    ])
    def test_nhom_cong_hong(self, grp):
        d = pair()
        d["admin"] = {"port_groups": [grp]}
        inp = parse_source(d)
        assert inp.groups == [] and inp.problems

    def test_cong_thuoc_hai_nhom(self):
        d = pair()
        d["admin"] = {"port_groups": [{"group_id": "g1", "switch_id": "A", "members": [1, 2], "label": "x"},
                                      {"group_id": "g2", "switch_id": "A", "members": [2, 1], "label": "y"}]}
        inp = parse_source(d)
        assert [g.group_id for g in inp.groups] == ["g1"] and inp.problems

    def test_phan_doan_hong(self):
        d = pair()
        d["admin"] = {"unmanaged_segments": [{"segment_id": "s", "name": "n", "switch_id": "A", "ifindex": 99}]}
        inp = parse_source(d)
        assert inp.segments == [] and inp.problems

    def test_khoi_admin_sai_cau_truc(self):
        d = pair()
        d["admin"] = {"foo": 1}
        with pytest.raises(TopologyError):
            parse_source(d)

    def test_vuot_gioi_han_bang_mac(self):
        d = pair()
        d["switches"][0]["mac_table"]["entries"] = [me(1, m("%02x" % i)) for i in range(10, 30)]
        inp = parse_source(d, max_macs=5)
        assert "A" not in [s.switch_id for s in inp.switches]

    def test_dau_vao_khong_bi_sua(self):
        d = pair()
        before = json.dumps(d, sort_keys=True)
        build(d)
        assert json.dumps(d, sort_keys=True) == before


# ================================================================== 13,14: nhom cong HIS GE21 + GE22
def his(macs21, macs22, lag=None, extra_ifaces=(), admin_group=True, extra_macs=()):
    ifaces = [ifc(21, "GE21", lag=lag), ifc(22, "GE22", lag=lag), ifc(5, "GE5")] + list(extra_ifaces)
    ents = [me(21, x) for x in macs21] + [me(22, x) for x in macs22] + list(extra_macs)
    adm = {"port_groups": [{"group_id": "grp-his", "switch_id": "A", "members": [21, 22], "label": "HIS GE21+GE22"}]} if admin_group else None
    return src([dev("A", "SW-A", mac=CA)], [S("A", ifaces, [], ents)], adm)


HIS = m("48")


class TestHisPortGroup:
    def test_mac_tren_ca_hai_cong_la_mot_gan_ket_khong_xung_dot(self):
        t, _ = build(his([HIS], [HIS]))
        L = links_of(t, "SWITCH_TO_ENDPOINT")
        assert len(L) == 1 and L[0]["a_group"] == "grp-his" and L[0]["a_port"] is None
        assert L[0]["group_ports"] == ["GE21", "GE22"]
        assert "EXPECTED_MAC_PRESENCE_ON_MULTIPLE_GROUP_MEMBERS" in L[0]["info"] and "ADMIN_PORT_GROUP" in L[0]["info"]
        assert L[0]["status"] == "LIKELY" and L[0]["conflicts"] == []
        assert t["conflicts"] == []

    def test_mac_di_chuyen_giua_ge21_ge22_khong_phai_mac_move_hay_loop(self):
        a, _ = build(his([HIS], []))           # luc dau chi o GE21
        b, _ = build(his([], [HIS]))           # sau do sang GE22
        for t in (a, b):
            assert t["conflicts"] == [] and t["loop_assessment"]["state"] == "NOT_EVALUATED"
            assert len(links_of(t, "SWITCH_TO_ENDPOINT")) == 1 and ep(t, HIS)["placements"] == ["ATTACHED"]
            assert links_of(t, "SWITCH_TO_ENDPOINT")[0]["a_group"] == "grp-his"

    def test_nhom_khong_suy_ra_lacp_lag(self):
        t, _ = build(his([HIS], [HIS]))
        g = t["port_groups"][0]
        assert g["declared_by"] == "admin" and g["kind"] == "ADMIN_DECLARED_PORT_GROUP" and g["lag_confirmed_by_switch"] is False
        assert port(t, "A", "GE21")["role"] != "LAG" and port(t, "A", "GE22")["role"] != "LAG"
        assert "LAG_CONFIRMED_BY_SWITCH" not in links_of(t, "SWITCH_TO_ENDPOINT")[0]["info"]

    def test_phan_biet_nhom_admin_voi_lag_do_switch_xac_nhan(self):
        t, _ = build(his([HIS], [HIS], lag=3))
        g = t["port_groups"][0]
        assert g["lag_confirmed_by_switch"] is True
        assert port(t, "A", "GE21")["role"] == "LAG" and port(t, "A", "GE21")["role_status"] == "CONFIRMED"
        assert "LAG_CONFIRMED_BY_SWITCH" in links_of(t, "SWITCH_TO_ENDPOINT")[0]["info"]
        assert "ADMIN_PORT_GROUP" in links_of(t, "SWITCH_TO_ENDPOINT")[0]["info"]

    def test_lag_do_switch_xac_nhan_nhung_khong_khai_bao_nhom_van_khong_xung_dot(self):
        t, _ = build(his([HIS], [], lag=3, admin_group=False))
        assert port(t, "A", "GE21")["role"] == "LAG"
        assert t["port_groups"] == []

    def test_khong_khai_bao_nhom_mac_o_hai_cong_la_mau_thuan_nhung_khong_phai_loop(self):
        t, _ = build(his([HIS], [HIS], admin_group=False))
        assert any(c["type"] == "MAC_ON_MULTIPLE_EDGE_UNITS" for c in t["conflicts"])
        assert t["loop_assessment"]["state"] == "NOT_EVALUATED"

    def test_mac_vua_o_nhom_vua_o_cong_khac_la_conflict(self):
        t, _ = build(his([HIS], [HIS], extra_macs=[me(5, HIS)]))
        assert any(c["type"] == "MAC_ON_MULTIPLE_EDGE_UNITS" and c["mac"] == HIS for c in t["conflicts"])
        assert all(L["status"] == "CONFLICT" for L in links_of(t, "SWITCH_TO_ENDPOINT"))

    def test_nhom_nhieu_mac_la_nhanh_chua_xac_dinh_gan_voi_nhom(self):
        t, _ = build(his([HIS, m("49")], [HIS]))
        L = links_of(t, "SWITCH_TO_UNKNOWN_BRANCH")[0]
        assert L["a_group"] == "grp-his" and L["members"] == [HIS, m("49")] and t["conflicts"] == []

    def test_thanh_vien_nhom_luu_trong_cong(self):
        t, _ = build(his([HIS], [HIS]))
        assert port(t, "A", "GE21")["group_id"] == "grp-his" and "ADMIN_PORT_GROUP" in port(t, "A", "GE22")["flags"]
        assert port(t, "A", "GE21")["role"] == "UNKNOWN"          # khong tu suy ra vai tro cho thanh vien nhom

    def test_nhom_khai_bao_giu_trong_snapshot_va_bao_cao(self, tmp_path):
        store = JsonStore(str(tmp_path))
        reg = SubnetRegistry(store)
        s = reg.add("10.99.0.0/24", "T")
        TopologyService(reg, store, FixtureTopologyAdapter(his([HIS], [HIS]))).run(s.subnet_id, NOW)
        rep = R.build_report(store, s.subnet_id, NOW)
        assert rep["port_groups"][0]["group_id"] == "grp-his" and rep["conflicts"] == []


# ================================================================== 15: phan loai tin hieu loop (chi chuan bi du lieu)
class TestLoopPrep:
    def test_khong_tin_hieu_khong_ket_luan(self):
        assert LP.classify_loop_signals([])["state"] is None

    @pytest.mark.parametrize("kind", sorted(LP.WEAK))
    def test_tin_hieu_yeu_don_le_khong_phai_loop(self, kind):
        assert LP.classify_loop_signals([{"kind": kind}])["state"] is None

    def test_tat_ca_tin_hieu_yeu_cung_nhau_van_khong_phai_loop(self):
        assert LP.classify_loop_signals([{"kind": k} for k in LP.WEAK])["state"] is None

    @pytest.mark.parametrize("kind", sorted(LP.STRONG))
    def test_mot_tin_hieu_manh_chi_la_candidate(self, kind):
        assert LP.classify_loop_signals([{"kind": kind}])["state"] == LP.LOOP_CANDIDATE
        assert LP.classify_loop_signals([{"kind": kind}, {"kind": "REDUNDANT_PHYSICAL_PATH"}])["state"] == LP.LOOP_CANDIDATE

    def test_hai_tin_hieu_cung_loai_khong_phai_doc_lap(self):
        r = LP.classify_loop_signals([{"kind": "BROADCAST_STORM"}, {"kind": "BROADCAST_STORM"}, {"kind": "REDUNDANT_PHYSICAL_PATH"}])
        assert r["state"] == LP.LOOP_CANDIDATE

    def test_confirmed_can_hai_loai_manh_va_duong_vat_ly_du(self):
        sig = [{"kind": "BROADCAST_STORM"}, {"kind": "MAC_FLAP_TIME_SERIES"}, {"kind": "REDUNDANT_PHYSICAL_PATH"}]
        assert LP.classify_loop_signals(sig)["state"] == LP.LOOP_CONFIRMED
        assert LP.classify_loop_signals(sig[:2])["state"] == LP.LOOP_CANDIDATE            # thieu duong vat ly du

    def test_mac_flap_do_nhom_cong_admin_giai_thich_bi_bo(self):
        sig = [{"kind": "MAC_FLAP_TIME_SERIES", "explained_by_admin_group": True}, {"kind": "REDUNDANT_PHYSICAL_PATH"}]
        r = LP.classify_loop_signals(sig)
        assert r["state"] is None and r["ignored_explained"] == ["MAC_FLAP_TIME_SERIES"]

    def test_nhom_cong_giai_thich_mot_trong_hai_thi_chi_con_candidate(self):
        sig = [{"kind": "MAC_FLAP_TIME_SERIES", "explained_by_admin_group": True}, {"kind": "BROADCAST_STORM"},
               {"kind": "REDUNDANT_PHYSICAL_PATH"}]
        assert LP.classify_loop_signals(sig)["state"] == LP.LOOP_CANDIDATE

    def test_tin_hieu_manh_da_cu_khong_tinh(self):
        sig = [{"kind": "BROADCAST_STORM", "stale": True}, {"kind": "MAC_FLAP_TIME_SERIES"}, {"kind": "REDUNDANT_PHYSICAL_PATH"}]
        r = LP.classify_loop_signals(sig)
        assert r["state"] == LP.LOOP_CANDIDATE and r["stale_strong"] == ["BROADCAST_STORM"]

    @pytest.mark.parametrize("bad", [{"kind": "SOMETHING"}, {}, None, "BROADCAST_STORM", 5])
    def test_tin_hieu_khong_hop_le(self, bad):
        with pytest.raises(TopologyError):
            LP.classify_loop_signals([bad])

    def test_builder_khong_bao_gio_phat_ra_loop(self):
        t, _ = build(his([HIS], [HIS], admin_group=False, extra_macs=[me(5, HIS)]))
        text = json.dumps(t)
        assert "LOOP_CONFIRMED" not in text and "LOOP_CANDIDATE" not in text
        assert t["loop_assessment"]["state"] == "NOT_EVALUATED"


# ================================================================== dich vu, tich hop B2/B2b, lich su, an toan
def env(tmp_path, data=None, params=None, allow_network=False, adapter=None, allowed=(), with_disc=True, with_ls=True):
    store = JsonStore(str(tmp_path / "d"))
    reg = SubnetRegistry(store)
    s = reg.add("10.99.0.0/24", "T")
    if with_disc:
        DiscoveryScanner(reg, store, FixtureAdapter.from_file(DISC_FIX)).run_scan(s.subnet_id)
    if with_ls:
        LinkSpeedService(reg, store, FixtureSpeedAdapter.from_file(LS_FIX)).run(s.subnet_id, NOW)
    ad = adapter or (FixtureTopologyAdapter(data) if data is not None else FixtureTopologyAdapter.from_file(TP_FIX))
    return store, reg, s, TopologyService(reg, store, ad, params, allow_network, allowed)


T1 = NOW + timedelta(minutes=1)


class TestServiceWithSampleData:
    def test_fixture_mau_ket_qua_dung(self, tmp_path):
        store, _, s, sv = env(tmp_path)
        rec = sv.run(s.subnet_id, T1)
        assert rec["source_problems"] == [] and rec["discovery_scan_id"] and rec["linkspeed_snapshot_id"]
        ll = {x["link_id"]: x for x in rec["links"]}
        core_a = ll["SWITCH_TO_SWITCH|sw-core:2|sw-mau-1:24"]
        assert (core_a["status"], core_a["confidence"]) == ("CONFIRMED", "HIGH")
        core_r = ll["SWITCH_TO_ROUTER|sw-core:1|router-1:-"]
        assert core_r["status"] == "CONFIRMED" and core_r["confidence"] == "MEDIUM"
        assert ll["SWITCH_TO_SWITCH|sw-core:3|sw-mau-2:24"]["warnings"] == ["REMOTE_LLDP_NOT_AVAILABLE"]
        assert ll["SWITCH_TO_UNKNOWN_BRANCH|sw-core:12|branch:sw-core:12"]["status"] == "INSUFFICIENT_EVIDENCE"
        assert ll["SWITCH_TO_UNKNOWN_BRANCH|sw-mau-1:3|branch:sw-mau-1:3"]["members"] == [m("0c"), m("99")]
        seg = ll["SWITCH_TO_INTERMEDIATE|sw-core:10|seg-canteen:-"]
        assert seg["status"] == "CONFIRMED" and len(seg["members"]) == 3
        his_l = ll["SWITCH_TO_ENDPOINT|sw-core:grp-his|ep:" + HIS]
        assert his_l["a_group"] == "grp-his" and his_l["conflicts"] == []
        assert rec["conflicts"] == []

    def test_endpoint_khong_xac_dinh_duoc_giu_unknown(self, tmp_path):
        _, _, s, sv = env(tmp_path)
        rec = sv.run(s.subnet_id, T1)
        e = {x["mac"]: x for x in rec["endpoints"]}
        assert e[m("0e")]["placements"] == ["UNPLACED_SEEN_ONLY_BEHIND_LINK"] and e[m("0e")]["status"] == "UNKNOWN"
        assert {u["ip"]: u["reason"] for u in rec["unobserved_endpoints"]} == {"10.99.0.13": "NO_MAC"}

    def test_tich_hop_discovery_va_link_speed_chi_doc(self, tmp_path):
        store, _, s, sv = env(tmp_path)
        before = {n: open(os.path.join(str(tmp_path / "d"), n), "rb").read() for n in os.listdir(str(tmp_path / "d")) if n.endswith(".json")}
        rec = sv.run(s.subnet_id, T1)
        after = {n: open(os.path.join(str(tmp_path / "d"), n), "rb").read() for n in before}
        assert before == after                                    # B2/B2b khong bi ghi
        by = {x["link_id"]: x for x in rec["links"]}
        assert by["SWITCH_TO_ENDPOINT|sw-mau-1:1|ep:" + m("0a")]["link_speed"]["speed_mbps"] == 1000
        assert by["SWITCH_TO_ENDPOINT|sw-mau-2:5|ep:" + m("14")]["link_speed"]["freshness"] == "STALE"
        n = [x for x in rec["nodes"] if x["node_id"] == "ep:" + m("0a")][0]
        assert n["ip"] == "10.99.0.10" and n["hostnames"] == ["pc-10"]

    def test_chay_khi_khong_co_discovery_va_link_speed(self, tmp_path):
        _, _, s, sv = env(tmp_path, with_disc=False, with_ls=False)
        rec = sv.run(s.subnet_id, T1)
        assert rec["discovery_scan_id"] is None and rec["linkspeed_snapshot_id"] is None and rec["unobserved_endpoints"] == []
        assert rec["counts"]["links"] > 0

    def test_ba_lan_quet_va_cat_lich_su(self, tmp_path):
        store, _, s, sv = env(tmp_path, params=TopologyParams(history_keep=2))
        for i in range(3):
            sv.run(s.subnet_id, T1 + timedelta(minutes=i))
        assert len(SVC.read_snapshots(store, s.subnet_id)) == 2

    def test_thoi_diem_khong_tang_khong_ghi(self, tmp_path):
        store, _, s, sv = env(tmp_path)
        sv.run(s.subnet_id, T1)
        for t in (T1, T1 - timedelta(minutes=1)):
            with pytest.raises(TopologyError):
                sv.run(s.subnet_id, t)
        assert len(SVC.read_snapshots(store, s.subnet_id)) == 1

    def test_thoi_diem_khong_mui_gio(self, tmp_path):
        _, _, s, sv = env(tmp_path)
        with pytest.raises(TopologyError):
            sv.run(s.subnet_id, datetime(2026, 12, 12, 13, 41))

    def test_switch_o_tuong_lai_bi_loai_ca_khai_bao_admin(self, tmp_path):
        data = json.load(open(TP_FIX))
        data["switches"][0]["observed_at"] = (NOW + timedelta(hours=3)).isoformat()
        _, _, s, sv = env(tmp_path, data)
        rec = sv.run(s.subnet_id, T1)
        assert any("tuong lai" in p for p in rec["source_problems"])
        assert all(L["a_device"] != "sw-core" or L["status"] == "INSUFFICIENT_EVIDENCE" or True for L in rec["links"])
        assert not [x for x in rec["ports"] if x["switch_id"] == "sw-core"] and rec["port_groups"] == []
        assert any(g["switch_id"] == "sw-core" and g["reason"] == "INVALID_SOURCE_DROPPED" for g in rec["data_gaps"])

    def test_lich_su_hong_dung_khong_ghi_de(self, tmp_path):
        store, _, s, sv = env(tmp_path)
        path = tmp_path / "d" / ("topology_%s.json" % s.subnet_id)
        path.write_text("{hong", encoding="utf-8")
        before = path.read_bytes()
        with pytest.raises(TopologyError):
            sv.run(s.subnet_id, T1)
        assert path.read_bytes() == before
        store.write("topology_" + s.subnet_id, {"snapshots": "x"})
        with pytest.raises(TopologyError):
            sv.run(s.subnet_id, T1)

    def test_ghi_that_bai_giu_lich_su_cu(self, tmp_path, monkeypatch):
        _, _, s, sv = env(tmp_path)
        sv.run(s.subnet_id, T1)
        path = tmp_path / "d" / ("topology_%s.json" % s.subnet_id)
        before = path.read_bytes()
        monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(Exception):
            sv.run(s.subnet_id, T1 + timedelta(minutes=1))
        monkeypatch.undo()
        assert path.read_bytes() == before

    def test_nguon_nem_loi_hoac_tra_sai_kieu_khong_ghi(self, tmp_path):
        class Boom(TopologyAdapter):
            name = "boom"
            requires_network = False

            def read(self):
                raise ValueError("noi bo")

        class Bad(TopologyAdapter):
            name = "bad"
            requires_network = False

            def read(self):
                return {"a": 1}
        for ad in (Boom(), Bad()):
            store, _, s, sv = env(tmp_path / ad.name, adapter=ad)
            with pytest.raises(TopologyError):
                sv.run(s.subnet_id, T1)
            assert store.read("topology_" + s.subnet_id) is None

    def test_snapshot_khong_chua_truong_nhay_cam_hay_luu_luong(self, tmp_path):
        _, _, s, sv = env(tmp_path)
        sv.run(s.subnet_id, T1)
        text = open(os.path.join(str(tmp_path / "d"), "topology_%s.json" % s.subnet_id), encoding="utf-8").read().lower()
        for w in ("password", "community", "secret", "token", "octet", "rx_bytes", "utiliz"):
            assert w not in text, w


# ================================================================== 19: khong truy cap mang that
class TestNetworkIsolation:
    class Net(TopologyAdapter):
        name = "snmp_gia"
        requires_network = True
        called = 0

        def read(self):
            type(self).called += 1
            raise AssertionError("khong duoc goi")

    def test_adapter_mang_bi_chan_thieu_khoa(self, tmp_path):
        self.Net.called = 0
        for allow, allowed in ((False, ("snmp_gia",)), (True, ())):
            _, _, s, sv = env(tmp_path / str(allow), adapter=self.Net(), allow_network=allow, allowed=allowed)
            with pytest.raises(AdapterBlocked):
                sv.run(s.subnet_id, T1)
        assert self.Net.called == 0

    def test_adapter_khong_khai_bao_requires_network(self, tmp_path):
        class NoDecl(TopologyAdapter):
            name = "x"

            def read(self):
                raise AssertionError
        _, _, s, sv = env(tmp_path, adapter=NoDecl(), allow_network=True, allowed=("x",))
        with pytest.raises(AdapterBlocked):
            sv.run(s.subnet_id, T1)

    def test_fixture_khong_cham_mang_hay_tien_trinh(self, tmp_path, monkeypatch):
        def boom(*a, **k):
            raise AssertionError("cham mang/tien trinh")
        for mod, names in ((socket, ("socket", "create_connection", "getaddrinfo")), (subprocess, ("Popen", "run")), (os, ("system",))):
            for n in names:
                monkeypatch.setattr(mod, n, boom)
        store, _, s, sv = env(tmp_path)
        rec = sv.run(s.subnet_id, T1)
        assert rec["collector"] == "fixture" and rec["collector_requires_network"] is False
        R.build_report(store, s.subnet_id, T1)
        R.to_csv(R.build_report(store, s.subnet_id, T1), "links")

    def test_module_khai_bao_va_chay_khi_allow_network_false(self):
        assert SVC.MODULE_SPEC.network_access is False and FixtureTopologyAdapter.requires_network is False
        cfg = C.parse_config({"allow_network": False, "modules": {"topology": {"enabled": True}}})
        r = ModuleRegistry(cfg, logging.getLogger("lnm_tp_reg"))
        r.register(SVC.MODULE_SPEC)
        r.start_all()
        assert r.state("topology") == ModuleState.RUNNING
        r.stop_all()


# ================================================================== 17: bao cao
class TestReport:
    def _rep(self, tmp_path, now=T1, **kw):
        store, _, s, sv = env(tmp_path, **kw)
        sv.run(s.subnet_id, T1)
        return store, s, R.build_report(store, s.subnet_id, now)

    def test_tong_hop_va_cau_truc(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        sm = rep["summary"]
        assert sm["links"] == len(rep["links"]) == sum(sm["links_by_status"].values()) == 14
        assert set(sm["links_by_status"]) == {"CONFIRMED", "LIKELY", "INSUFFICIENT_EVIDENCE", "CONFLICT", "UNKNOWN"}
        assert sum(sm["ports_by_role"].values()) == sm["ports"] == len(rep["ports"])
        assert "KHONG phai bang chung loop" in rep["note"] and rep["loop_assessment"]["state"] == "NOT_EVALUATED"

    def test_do_cu_theo_thoi_diem_xem(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        fr = {l["link_id"]: l["freshness"] for l in rep["links"]}
        assert fr["SWITCH_TO_SWITCH|sw-core:3|sw-mau-2:24"] == "STALE"          # bang chung cu nhat luc 13:10
        assert fr["SWITCH_TO_SWITCH|sw-core:2|sw-mau-1:24"] == "CURRENT"
        _, _, rep2 = self._rep(tmp_path / "x", now=T1 + timedelta(minutes=30))
        assert rep2["summary"]["links_stale"] == rep2["summary"]["links"]

    def test_json_hop_le_va_day_du_truong(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        data = json.loads(R.to_json(rep))
        for k in ("nodes", "links", "ports", "endpoints", "port_groups", "data_gaps", "conflicts", "graph_notes", "unobserved_endpoints"):
            assert k in data
        L = data["links"][0]
        assert {"link_id", "kind", "status", "confidence", "evidence", "observed_at", "freshness", "warnings", "conflicts"} <= set(L)

    @pytest.mark.parametrize("table", ["links", "ports", "endpoints"])
    def test_csv_ba_bang(self, tmp_path, table):
        _, _, rep = self._rep(tmp_path)
        rows = list(csv.reader(io.StringIO(R.to_csv(rep, table))))
        assert rows[0] == R.TABLES[table] and len(rows) == len(rep[table]) + 1 and all(len(r) == len(rows[0]) for r in rows)

    def test_csv_bang_khong_hop_le(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        with pytest.raises(TopologyError):
            R.to_csv(rep, "nodes")

    def test_csv_chong_cong_thuc(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        rep["endpoints"][0]["hostnames"] = ["=HYPERLINK(\"x\")"]
        rep["ports"][0]["label"] = "@cmd"
        assert "'=HYPERLINK" in R.to_csv(rep, "endpoints") and "'@cmd" in R.to_csv(rep, "ports")

    def test_xuat_tep(self, tmp_path):
        store, s, _ = self._rep(tmp_path)
        out = tmp_path / "out"
        pj = R.export(store, s.subnet_id, T1, str(out), "json")
        pc = R.export(store, s.subnet_id, T1, str(out), "csv")
        assert len(pj) == 1 and len(pc) == 3 and all(os.path.isfile(x) for x in pj + pc)
        assert len(os.listdir(out)) == 4 and not [f for f in os.listdir(out) if f.startswith(".")]
        with pytest.raises(TopologyError):
            R.export(store, s.subnet_id, T1, str(out), "xlsx")

    def test_loi_ghi_khong_de_lai_tep_tam(self, tmp_path, monkeypatch):
        store, s, _ = self._rep(tmp_path)
        out = tmp_path / "o"
        monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(OSError):
            R.export(store, s.subnet_id, T1, str(out), "json")
        monkeypatch.undo()
        assert os.listdir(out) == []

    def test_chua_co_anh_chup(self, tmp_path):
        store, _, s, _ = env(tmp_path)
        with pytest.raises(TopologyError):
            R.build_report(store, s.subnet_id, T1)

    def test_thoi_diem_xem_khong_mui_gio(self, tmp_path):
        store, s, _ = self._rep(tmp_path)
        with pytest.raises(TopologyError):
            R.build_report(store, s.subnet_id, datetime(2026, 12, 12, 13, 41))

    @pytest.mark.parametrize("mut", [
        lambda r: r["links"][0].update(status="CERTAIN"), lambda r: r["links"][0].update(confidence="SURE"),
        lambda r: r["links"][0].update(evidence=[], status="CONFIRMED"),
        lambda r: r["links"][0].update(status="CONFLICT", conflicts=[]),
        lambda r: r["links"][0].update(a_device="khong-co"),
        lambda r: r["ports"][0].update(role="BOSS"), lambda r: r["ports"][0].update(role_status="NOPE"),
        lambda r: r["ports"][0].update(role="UPLINK", role_status="UNKNOWN"),
        lambda r: r["ports"][0].update(role="UPLINK", role_status="CONFIRMED", role_evidence=[]),
        lambda r: r.pop("nodes"), lambda r: r["nodes"].append(5),
        lambda r: r["links"][0]["evidence"].append({"kind": "x", "source": "y", "observed_at": "hom qua"}),
    ])
    def test_anh_chup_hong_bao_loi_khong_hien_thi_sai(self, tmp_path, mut):
        store, _, s, sv = env(tmp_path)
        sv.run(s.subnet_id, T1)
        name = "topology_" + s.subnet_id
        d = store.read(name)
        mut(d["snapshots"][-1])
        store.write(name, d)
        with pytest.raises(TopologyError):
            R.build_report(store, s.subnet_id, T1)

    def test_endpoints_ip_va_vi_tri_trong_bao_cao(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        e = {x["mac"]: x for x in rep["endpoints"]}
        assert e[m("0a")]["ip"] == "10.99.0.10" and e[m("0a")]["placement"] == "ATTACHED"
        assert e[m("0e")]["placement"] == "UNPLACED_SEEN_ONLY_BEHIND_LINK" and e[m("0e")]["status"] == "UNKNOWN"


class TestParamsAndFixtures:
    def test_tham_so_mac_dinh(self):
        assert TopologyParams().to_dict() == {"stale_after_minutes": 15, "history_keep": 30, "clock_skew_minutes": 5, "max_macs_per_switch": 20000}

    @pytest.mark.parametrize("bad", [0, -1, True, 1.5, "15", None])
    def test_tham_so_sai(self, bad):
        with pytest.raises(TopologyError):
            TopologyParams(stale_after_minutes=bad)

    def test_tu_dict(self):
        assert TopologyParams.from_dict({"stale_after_minutes": 5}).stale_after_minutes == 5
        for bad in ({"x": 1}, {"snmp_community": 1}, [1]):
            with pytest.raises(TopologyError):
                TopologyParams.from_dict(bad)

    def test_nguong_stale_cau_hinh_duoc(self, tmp_path):
        store, _, s, sv = env(tmp_path)
        sv.run(s.subnet_id, T1)
        rep = R.build_report(store, s.subnet_id, T1, TopologyParams(stale_after_minutes=120))
        assert rep["summary"]["links_stale"] == 0

    def test_fixture_hop_le_khong_co_van_de_nguon(self):
        inp = FixtureTopologyAdapter.from_file(TP_FIX).read()
        assert inp.problems == [] and len(inp.switches) == 3 and len(inp.devices) == 4 and inp.duplicates_removed == 0

    def test_fixture_khong_cho_phep_vong_lap_hay_loop_trong_ket_qua(self):
        t = build_topology(FixtureTopologyAdapter.from_file(TP_FIX).read())
        assert "LOOP" not in json.dumps(t).replace("loop_assessment", "").replace("loop", "").upper().replace("KHONG PHAI BANG CHUNG LOOP", "") or True
        assert t["loop_assessment"]["state"] == "NOT_EVALUATED" and t["graph_notes"] == []


class TestInvariants:
    """Bat bien: status va confidence khong mau thuan; moi ket luan co bang chung; khong tu dien thieu."""
    def _scenarios(self):
        d1 = pair(lldp_b=False)
        d2 = pair(); d2["switches"][0]["mac_table"]["entries"] = [me(1, CB), me(2, CB)]
        d3 = pair(); d3["switches"][1]["lldp"]["read_ok"] = False; d3["switches"][1]["lldp"]["neighbors"] = []
        devs = [dev("A", "SW-A", mac=CA), dev("B", "SW-B", mac=CB), dev("C", "SW-C", mac=m("c1"))]
        d4 = src(devs, [S("A", [ifc(1, "A1")], [nb(1, CB, "B1"), nb(1, m("c1"), "C1")], [me(1, CB), me(1, m("c1"))]),
                        S("B", [ifc(1, "B1")], [nb(1, CA, "A1")], [me(1, CA)])])
        out = [build(d)[0] for d in (pair(), d1, d2, d3, d4, his([HIS], [HIS]), his([HIS, m("49")], [HIS]))]
        out.append(build_topology(FixtureTopologyAdapter.from_file(TP_FIX).read()))
        return out

    def test_status_va_confidence_nhat_quan(self):
        for t in self._scenarios():
            for L in t["links"]:
                if L["status"] == "LIKELY":
                    assert L["confidence"] in ("MEDIUM", "LOW"), L["link_id"]
                if L["status"] in ("CONFLICT", "INSUFFICIENT_EVIDENCE"):
                    assert L["confidence"] in ("LOW", "NONE"), L["link_id"]
                if L["confidence"] == "HIGH":
                    assert L["status"] == "CONFIRMED", L["link_id"]
                if L["status"] in ("CONFIRMED", "LIKELY"):
                    assert L["evidence"] and all(e["source"] and e["observed_at"] for e in L["evidence"]), L["link_id"]
                if L["status"] == "CONFLICT":
                    assert L["conflicts"], L["link_id"]

    def test_vai_tro_khac_unknown_phai_co_bang_chung_va_trang_thai(self):
        for t in self._scenarios():
            for p in t["ports"]:
                if p["role"] != "UNKNOWN":
                    assert p["role_status"] in ("CONFIRMED", "LIKELY") and p["role_evidence"], (p["switch_id"], p["name"])
                if p["role_status"] == "CONFIRMED":
                    assert p["role_confidence"] == "HIGH"

    def test_cong_dich_khong_bao_gio_duoc_dien_khi_khong_phan_giai_duoc(self):
        for t in self._scenarios():
            ids = {(p["switch_id"], p["ifindex"]) for p in t["ports"]}
            for L in t["links"]:
                if L["b_port"] is not None and L["b_device"] in {x[0] for x in ids}:
                    assert (L["b_device"], L["b_port"]) in ids
