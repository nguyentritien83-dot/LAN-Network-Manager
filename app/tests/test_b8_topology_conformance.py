"""B8: doi chieu Topology THAT (B3, loop_prep) + module moi mac_events voi quy tac da chot. Du lieu TONG HOP."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.topology import loop_prep as LP                         # noqa: E402
from lnm.modules.topology.adapters import parse_source                   # noqa: E402
from lnm.modules.topology.builder import build_topology                  # noqa: E402
from lnm.modules.topology.mac_events import detect_mac_events            # noqa: E402

with open(os.path.join(ROOT, "fixtures", "b8", "topology_cases.json"), encoding="utf-8") as f:
    DATA = json.load(f)
TZ = timezone(timedelta(hours=7))
T0 = datetime(2026, 12, 12, 13, 38, tzinfo=TZ)


def mac(n):
    return "02:00:00:00:%02x:%02x" % (n // 256, n % 256)


def dev(i, name):
    return {"device_id": i, "name": name, "kind": "switch", "macs": [mac(0xA000 + ord(i[0]))]}


def ifc(i, name, vm=None, lag=None):
    return {"ifindex": i, "name": name, "oper_status": "up", "vlan_mode": vm, "lag_id": lag, "label": None}


def switch(sid, ifaces, macs, lldp_ok=True, admin_groups=None):
    d = {"switch_id": sid, "observed_at": T0.isoformat(), "interfaces": ifaces,
         "lldp": {"read_ok": lldp_ok, "neighbors": []},
         "mac_table": {"read_ok": True, "entries": [{"ifindex": i, "mac": m, "vlan": 1} for i, m in macs]}}
    return d


def build(ifaces, macs, lldp_ok=True, groups=None, sid="A"):
    data = {"devices": [dev(sid, "SW-" + sid)], "switches": [switch(sid, ifaces, macs, lldp_ok)]}
    if groups:
        data["admin"] = {"port_groups": groups}
    inp = parse_source(data)
    return build_topology(inp, [], [])


def role_of(t, sid, name):
    return [p for p in t["ports"] if p["switch_id"] == sid and p["name"] == name][0]["role"]


def test_access_can_hai_chi_bao_doc_lap():
    t = build([ifc(1, "GE4", vm="access")], [(1, mac(1))])
    assert role_of(t, "A", "GE4") == "ACCESS"


def test_mot_chi_bao_khong_du_thanh_access():
    t = build([ifc(1, "GE6")], [(1, mac(1))])
    assert role_of(t, "A", "GE6") == "UNKNOWN"


def test_nhieu_mac_khong_bao_gio_tu_thanh_trunk_hay_uplink():
    t = build([ifc(1, "GE2")], [(1, mac(i)) for i in range(1, 27)])
    assert role_of(t, "A", "GE2") not in ("TRUNK", "UPLINK", "LAG")


def test_lag_chi_khi_co_lag_id_tren_it_nhat_hai_cong():
    t = build([ifc(1, "GE21", lag=7), ifc(2, "GE22", lag=7), ifc(3, "GE9", lag=8)], [])
    assert role_of(t, "A", "GE21") == "LAG" and role_of(t, "A", "GE22") == "LAG"
    assert role_of(t, "A", "GE9") != "LAG"


def test_nhom_cong_his_khong_bi_suy_ra_la_lag():
    grp = [{"group_id": "grp-his", "switch_id": "A", "members": [21, 22], "label": "HIS GE21+GE22"}]
    t = build([ifc(21, "GE21"), ifc(22, "GE22")], [], groups=grp)
    assert role_of(t, "A", "GE21") != "LAG" and role_of(t, "A", "GE22") != "LAG"
    assert t["port_groups"] and t["port_groups"][0]["group_id"] == "grp-his"


def test_lldp_khong_doc_duoc_khong_giup_xac_dinh_access():
    # LLDP chua doc: 'mot MAC va khong co neighbor' KHONG duoc tinh la chi bao (UNKNOWN khong phai NO_NEIGHBOR)
    t = build([ifc(1, "GE12", vm="access")], [(1, mac(1))], lldp_ok=False)
    assert role_of(t, "A", "GE12") == "UNKNOWN"


def test_loop_luon_not_evaluated_trong_b3():
    t = build([ifc(1, "GE1")], [])
    assert t["loop_assessment"]["state"] == "NOT_EVALUATED"


def _signals(kinds):
    return [{"kind": k} for k in kinds]


def test_loop_confirmed_can_hai_tin_hieu_manh_va_duong_vat_ly_du():
    strong = sorted(LP.STRONG)
    assert len(strong) >= 2
    r = LP.classify_loop_signals(_signals(strong[:2] + ["REDUNDANT_PHYSICAL_PATH"]))
    assert r["state"] == LP.LOOP_CONFIRMED


def test_loop_khong_xac_nhan_khi_thieu_bang_chung():
    strong = sorted(LP.STRONG)
    assert LP.classify_loop_signals([])["state"] is None                                            # khong co gi
    assert LP.classify_loop_signals(_signals(strong[:1] + ["REDUNDANT_PHYSICAL_PATH"]))["state"] != LP.LOOP_CONFIRMED
    assert LP.classify_loop_signals(_signals(strong[:2]))["state"] != LP.LOOP_CONFIRMED              # thieu duong vat ly du
    assert LP.classify_loop_signals(_signals(["MAC_ON_MULTIPLE_PORTS", "REDUNDANT_PHYSICAL_PATH"]))["state"] is None   # chi tin hieu yeu


def test_tin_hieu_duoc_giai_thich_boi_nhom_cong_bi_bo_qua():
    strong = sorted(LP.STRONG)
    sig = [{"kind": strong[0], "explained_by_admin_group": True}, {"kind": strong[1]}, {"kind": "REDUNDANT_PHYSICAL_PATH"}]
    assert LP.classify_loop_signals(sig)["state"] != LP.LOOP_CONFIRMED


# ---- mac_events (module moi B8)
@pytest.mark.parametrize("case", DATA["mac_events"], ids=lambda c: c["id"])
def test_su_kien_mac(case):
    ev, sup = detect_mac_events(case["snaps"], DATA["port_groups"])
    assert len(ev) == case["events"] and len(sup) == case["suppressed"], case["desc"]
    if "types" in case:
        assert [e["type"] for e in ev] == case["types"]


def test_mot_cong_khong_the_thuoc_hai_nhom():
    with pytest.raises(ValueError):
        detect_mac_events([], {"A": ["GE1"], "B": ["GE1"]})
