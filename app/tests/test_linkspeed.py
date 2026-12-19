"""Kiem thu B2b: Link Speed (toc do lien ket), tach biet voi Traffic Usage."""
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
from lnm.modules.discovery.models import AdapterBlocked, normalize_mac    # noqa: E402
from lnm.modules.discovery.scanner import DiscoveryScanner               # noqa: E402
from lnm.modules.linkspeed import adapters as A                          # noqa: E402
from lnm.modules.linkspeed import attribution as AT                      # noqa: E402
from lnm.modules.linkspeed import models as M                            # noqa: E402
from lnm.modules.linkspeed import service as SVC                         # noqa: E402
from lnm.modules.linkspeed.service import LinkSpeedService               # noqa: E402
from lnm.modules.linkspeed.adapters import FixtureSpeedAdapter, SpeedAdapter, parse_source   # noqa: E402
from lnm.modules.linkspeed.models import LinkSpeedError, LinkSpeedParams, PortObs, Reason     # noqa: E402
from lnm.modules.reports import linkspeed_report as R                    # noqa: E402
from lnm.modules.subnets.subnets import SubnetRegistry                   # noqa: E402
from lnm.storage.json_store import JsonStore                             # noqa: E402

TZ = timezone(timedelta(hours=7))
NOW = datetime(2026, 12, 12, 13, 40, tzinfo=TZ)
DISC_FIX = os.path.join(ROOT, "fixtures", "discovery_scans_10_99_0_0_24.json")
LS_FIX = os.path.join(ROOT, "fixtures", "linkspeed_10_99_0_0_24.json")
P = LinkSpeedParams()
MA, MB, MC = "02:00:00:00:00:0a", "02:00:00:00:00:0b", "02:00:00:00:00:0c"


def port(i=1, macs=(MA,), role="access", oper="up", bps=1_000_000_000, high=1000, lldp=False, name=None):
    return {"ifindex": i, "name": name or "Gi1/0/%d" % i, "oper_status": oper, "if_speed_bps": bps,
            "if_high_speed_mbps": high, "role": role, "lldp_neighbor": lldp, "macs": list(macs)}


def sw(ports, sid="sw1", at=NOW - timedelta(minutes=2), ok=True):
    return {"switch_id": sid, "name": sid.upper(), "observed_at": at.isoformat(), "mac_table_ok": ok, "ports": ports}


def src(switches=(), agents=(), inter=()):
    return {"switches": list(switches), "agents": list(agents), "intermediate_macs": list(inter)}


def attr(data, macs=(MA,), ip="10.99.0.10"):
    s = parse_source(data)
    assert not s.problems, s.problems
    return AT.attribute(ip, list(macs), [], s.switches, s.agents, s.intermediate_macs, P)


def agent(mac=MA, speed=1000, at=NOW - timedelta(minutes=1)):
    return {"mac": mac, "observed_at": at.isoformat(), "link_speed_mbps": speed, "nic_name": "Ethernet"}


# ---------------------------------------------------------------- nhom va nhan
class TestGroups:
    @pytest.mark.parametrize("v,g", [(10, "10"), (100, "100"), (1000, "1000"), (2500, "OTHER"), (10000, "OTHER"),
                                     (1, "OTHER"), (1001, "OTHER"), (999, "OTHER"), (40000, "OTHER"), (None, "UNKNOWN")])
    def test_nhom(self, v, g):
        assert M.group_of(v).value == g

    def test_khong_ep_toc_do_cao_ve_1000(self):
        assert M.group_of(2500) is not M.Group.G1000 and M.group_of(10000) is not M.Group.G1000

    def test_nhan_ban_do(self):
        assert M.map_label(None) == "Unknown" and M.map_label(100) == "100 Mbps" and M.map_label(1000) == "1 Gbps"
        assert M.map_label(2500) == "2.5 Gbps" and M.map_label(10000) == "10 Gbps" and M.map_label(1000, True).endswith("(cũ)")

    def test_nhan_viet(self):
        assert M.GROUP_LABEL_VI["OTHER"] == "Khác" and M.GROUP_LABEL_VI["UNKNOWN"] == "Unknown"


class TestParams:
    def test_mac_dinh_15_phut(self):
        assert LinkSpeedParams().to_dict() == {"stale_after_minutes": 15, "history_keep": 30, "clock_skew_minutes": 5}

    @pytest.mark.parametrize("bad", [0, -1, True, 1.5, "15", None])
    def test_sai(self, bad):
        with pytest.raises(LinkSpeedError):
            LinkSpeedParams(stale_after_minutes=bad)

    def test_tu_dict(self):
        assert LinkSpeedParams.from_dict({"stale_after_minutes": 5}).stale_after_minutes == 5
        for bad in ({"x": 1}, {"snmp_community": 1}, [1]):
            with pytest.raises(LinkSpeedError):
                LinkSpeedParams.from_dict(bad)

    def test_do_cu_tinh_theo_thoi_diem_xem(self):
        t = NOW
        assert M.freshness(t - timedelta(minutes=15), t, P) == "CURRENT"
        assert M.freshness(t - timedelta(minutes=15, seconds=1), t, P) == "STALE"
        assert M.freshness(None, t, P) == "NONE"
        assert M.freshness(t - timedelta(minutes=6), t, LinkSpeedParams(stale_after_minutes=5)) == "STALE"


# ---------------------------------------------------------------- doc toc do cong
def pobs(**kw):
    d = dict(ifindex=1, name="x", oper_status="up", if_speed_bps=None, if_high_speed_mbps=None, role="access",
             lldp_neighbor=False, macs=(MA,))
    d.update(kw)
    return PortObs(**d)


class TestPortSpeed:
    def test_high_speed_uu_tien(self):
        assert AT.port_speed(pobs(if_speed_bps=1_000_000_000, if_high_speed_mbps=1000))[:3] == (1000, "switch:ifHighSpeed", None)

    def test_chi_ifspeed(self):
        assert AT.port_speed(pobs(if_speed_bps=100_000_000))[:3] == (100, "switch:ifSpeed", None)
        assert AT.port_speed(pobs(if_speed_bps=10_000_000))[0] == 10

    def test_ifspeed_bao_hoa_khong_dung(self):
        assert AT.port_speed(pobs(if_speed_bps=4294967295))[2] == Reason.SPEED_UNAVAILABLE
        assert AT.port_speed(pobs(if_speed_bps=4294967295, if_high_speed_mbps=10000))[0] == 10000

    def test_khong_co_hoac_bang_0(self):
        assert AT.port_speed(pobs())[2] == Reason.SPEED_UNAVAILABLE
        assert AT.port_speed(pobs(if_speed_bps=0, if_high_speed_mbps=0))[2] == Reason.SPEED_UNAVAILABLE

    def test_ifspeed_le_khong_chia_het(self):
        assert AT.port_speed(pobs(if_speed_bps=123456))[2] == Reason.SPEED_INVALID

    def test_gia_tri_qua_lon(self):
        assert AT.port_speed(pobs(if_high_speed_mbps=2_000_000))[2] == Reason.SPEED_INVALID

    def test_hai_truong_lech_nhau_co_co(self):
        sp, src_, r, flags = AT.port_speed(pobs(if_speed_bps=100_000_000, if_high_speed_mbps=1000))
        assert sp == 1000 and "SPEED_FIELDS_DISAGREE" in flags

    def test_toc_do_la_khong_ep_ve_nhom(self):
        assert AT.port_speed(pobs(if_high_speed_mbps=2500))[0] == 2500
        assert AT.port_speed(pobs(if_high_speed_mbps=45))[0] == 45


# ---------------------------------------------------------------- gan toc do
class TestAttribution:
    def test_gan_dung_cong_access_mot_mac(self):
        r = attr(src([sw([port()])]))
        assert (r["speed_mbps"], r["group"], r["attribution_kind"], r["source"]) == (1000, "1000", M.KIND_SWITCH, "switch:ifHighSpeed")
        assert (r["switch_id"], r["port_ifindex"], r["port_name"], r["unknown_reason"]) == ("sw1", 1, "Gi1/0/1", None)
        assert r["observed_at"] == (NOW - timedelta(minutes=2)).isoformat()

    def test_cong_nhieu_mac_la_unknown(self):
        assert attr(src([sw([port(macs=(MA, MB))])]))["unknown_reason"] == "PORT_MULTI_MAC"

    @pytest.mark.parametrize("role,reason", [("trunk", "PORT_ROLE_TRUNK"), ("uplink", "PORT_ROLE_UPLINK"), ("lag", "PORT_ROLE_LAG"),
                                             ("unknown", "PORT_ROLE_UNKNOWN")])
    def test_vai_tro_cong_khong_phai_access(self, role, reason):
        r = attr(src([sw([port(role=role)])]))
        assert r["unknown_reason"] == reason and r["speed_mbps"] is None and r["group"] == "UNKNOWN"

    @pytest.mark.parametrize("role", ["trunk", "uplink", "lag"])
    def test_khong_gan_ke_ca_khi_cong_chi_co_mot_mac(self, role):
        assert attr(src([sw([port(role=role, macs=(MA,))])]))["speed_mbps"] is None

    def test_thiet_bi_noi_sau_uplink_cua_switch_loi_va_access_cua_switch_bien(self):
        core = sw([port(24, macs=(MA, MB, MC), role="uplink", high=10000)], sid="core")
        edge = sw([port(3, macs=(MA,))], sid="edge")
        r = attr(src([core, edge]))
        assert r["switch_id"] == "edge" and r["speed_mbps"] == 1000

    def test_mac_tren_hai_cong_access(self):
        r = attr(src([sw([port(1), port(2)])]))
        assert r["unknown_reason"] == "MAC_ON_MULTIPLE_PORTS"
        r = attr(src([sw([port(1)], sid="a"), sw([port(1)], sid="b")]))
        assert r["unknown_reason"] == "MAC_ON_MULTIPLE_PORTS"

    def test_cong_access_va_cong_chua_ro_vai_tro_thi_khong_chac(self):
        r = attr(src([sw([port(1)]), sw([port(2, role="unknown")], sid="o")]))
        assert r["unknown_reason"] == "PORT_ROLE_UNKNOWN"

    def test_lang_gieng_lldp_la_thiet_bi_trung_gian(self):
        assert attr(src([sw([port(lldp=True)])]))["unknown_reason"] == "INTERMEDIATE_DEVICE"

    def test_mac_trung_gian_da_biet(self):
        r = attr(src([sw([port()])], inter=[MA.upper()]))
        assert r["unknown_reason"] == "INTERMEDIATE_DEVICE" and r["speed_mbps"] is None

    def test_cong_khong_up(self):
        for st in ("down", "unknown"):
            assert attr(src([sw([port(oper=st)])]))["unknown_reason"] == "PORT_NOT_UP"

    def test_bang_mac_khong_doc_duoc(self):
        r = attr(src([sw([port()], ok=False)]))
        assert r["unknown_reason"] == "MAC_TABLE_NOT_READ" and r["speed_mbps"] is None and r["observed_at"]

    def test_mot_switch_doc_duoc_mot_switch_lien_quan_doc_loi_thi_khong_gan(self):
        # (B2b chinh 12/12 13:46) thay cho quy tac cu "van gan, kem co"
        r = attr(src([sw([port()]), sw([], sid="bad", ok=False)]))
        assert r["speed_mbps"] is None and r["group"] == "UNKNOWN" and r["unknown_reason"] == "MAC_TABLE_NOT_READ"
        assert "PARTIAL_SWITCH_COVERAGE" in r["flags"] and r["switch_id"] == "bad" and r["attribution_kind"] is None

    def test_mac_khong_thay_nhung_co_switch_chua_doc_duoc_la_chua_doc(self):
        r = attr(src([sw([port(macs=(MB,))]), sw([], sid="bad", ok=False)]))
        assert r["unknown_reason"] == "MAC_TABLE_NOT_READ"

    def test_khong_co_du_lieu_switch(self):
        assert attr(src([]))["unknown_reason"] == "NO_SWITCH_DATA"

    def test_mac_khong_thay(self):
        assert attr(src([sw([port(macs=(MB,))])]))["unknown_reason"] == "MAC_NOT_FOUND"

    def test_khong_mac_va_nhieu_mac_tren_thiet_bi(self):
        assert attr(src([sw([port()])]), macs=())["unknown_reason"] == "NO_MAC"
        assert attr(src([sw([port()])]), macs=(MA, MB))["unknown_reason"] == "IP_CONFLICT_MULTI_MAC"

    def test_toc_do_khong_do_duoc(self):
        assert attr(src([sw([port(bps=None, high=None)])]))["unknown_reason"] == "SPEED_UNAVAILABLE"
        assert attr(src([sw([port(bps=123456, high=None)])]))["unknown_reason"] == "SPEED_INVALID"

    def test_2500_va_10000_la_khac(self):
        assert attr(src([sw([port(bps=4294967295, high=2500)])]))["group"] == "OTHER"
        assert attr(src([sw([port(bps=4294967295, high=10000)])]))["group"] == "OTHER"


class TestAgentRules:
    def test_agent_chi_dung_khi_khong_co_du_lieu_switch(self):
        r = attr(src([], [agent(speed=1000)]))
        assert (r["speed_mbps"], r["attribution_kind"], r["source"]) == (1000, M.KIND_AGENT, "agent:os_link_speed")
        assert r["switch_id"] is None and "AGENT_ONLY" in r["flags"]
        assert attr(src([sw([port(macs=(MB,))])], [agent()]))["attribution_kind"] == M.KIND_AGENT        # MAC_NOT_FOUND
        # (B2b chinh 12/12 13:46) bang MAC cua switch lien quan khong doc duoc -> KHONG dung Agent de vuot qua
        r2 = attr(src([sw([port()], ok=False)], [agent()]))
        assert r2["attribution_kind"] is None and r2["speed_mbps"] is None and r2["unknown_reason"] == "MAC_TABLE_NOT_READ"

    @pytest.mark.parametrize("ports,kw", [
        ([port(role="uplink")], {}), ([port(role="trunk")], {}), ([port(role="lag")], {}), ([port(macs=(MA, MB))], {}),
        ([port(lldp=True)], {}), ([port(oper="down")], {}), ([port(role="unknown")], {}),
    ])
    def test_agent_khong_vuot_qua_uplink_trunk_lag_nhieu_mac_trung_gian(self, ports, kw):
        r = attr(src([sw(ports)], [agent()]))
        assert r["speed_mbps"] is None and r["attribution_kind"] is None

    def test_agent_khong_vuot_qua_thiet_bi_trung_gian_da_biet(self):
        assert attr(src([], [agent()], inter=[MA]))["speed_mbps"] is None

    def test_agent_khong_co_toc_do_thi_unknown(self):
        assert attr(src([], [agent(speed=None)]))["speed_mbps"] is None
        assert attr(src([], [agent(speed=0)]))["speed_mbps"] is None

    def test_khong_ghi_de_toc_do_switch_nhung_ghi_nhan_lech(self):
        r = attr(src([sw([port(high=1000)])], [agent(speed=100)]))
        assert r["speed_mbps"] == 1000 and r["attribution_kind"] == M.KIND_SWITCH and "SOURCES_DISAGREE" in r["flags"]

    def test_agent_moi_nhat_duoc_chon(self):
        a1, a2 = agent(speed=100, at=NOW - timedelta(minutes=9)), agent(speed=1000, at=NOW - timedelta(minutes=1))
        assert attr(src([], [a1, a2]))["speed_mbps"] == 1000


# ---------------------------------------------------------------- phan tich nguon
class TestSourceParsing:
    def test_truong_la_luu_luong_bi_loai(self):
        p = port()
        p["in_octets"] = 12345
        s = parse_source(src([sw([p])]))
        assert s.switches == [] and any("bi loai" in x for x in s.problems)

    @pytest.mark.parametrize("k", ["rx_bytes", "tx_bytes", "ifHCInOctets", "utilization", "download_mbps", "upload_mbps"])
    def test_khong_nhan_bat_ky_truong_luu_luong_nao(self, k):
        p = port()
        p[k] = 1
        assert parse_source(src([sw([p])])).switches == []

    @pytest.mark.parametrize("k", ["snmp_community", "community", "password", "auth_key", "token", "secret"])
    def test_truong_nhay_cam_bi_tu_choi_ca_nguon(self, k):
        d = src([sw([port()])])
        d["switches"][0][k] = "x"
        with pytest.raises(LinkSpeedError):
            parse_source(d)

    def test_nhay_cam_long_sau(self):
        d = src([sw([port()])])
        d["switches"][0]["ports"][0]["snmp_community"] = "x"
        with pytest.raises(LinkSpeedError):
            parse_source(d)

    @pytest.mark.parametrize("mut", [
        lambda p: p.update(ifindex=0), lambda p: p.update(ifindex=True), lambda p: p.update(oper_status="UP"),
        lambda p: p.update(role="core"), lambda p: p.update(macs="x"), lambda p: p.update(macs=["zz"]),
        lambda p: p.update(macs=["ff:ff:ff:ff:ff:ff"]), lambda p: p.update(if_high_speed_mbps=-1),
        lambda p: p.update(if_high_speed_mbps=True), lambda p: p.update(if_speed_bps="1000"),
        lambda p: p.update(lldp_neighbor="no"), lambda p: p.update(name=""), lambda p: p.pop("macs"),
    ])
    def test_cong_hong_loai_ca_switch_va_ghi_van_de(self, mut):
        p = port()
        mut(p)
        s = parse_source(src([sw([p])]))
        assert s.switches == [] and s.problems

    def test_ifindex_trung_va_switch_trung(self):
        assert parse_source(src([sw([port(1), port(1)])])).switches == []
        s = parse_source(src([sw([port(1)]), sw([port(2)])]))
        assert len(s.switches) == 1 and s.problems

    def test_thoi_gian_khong_mui_gio_bi_loai(self):
        x = sw([port()])
        x["observed_at"] = "2026-12-12T13:38:00"
        assert parse_source(src([x])).switches == []
        a = agent()
        a["observed_at"] = "hom nay"
        assert parse_source(src([], [a])).agents == []

    def test_cau_truc_sai(self):
        for bad in (None, [], {"foo": 1}, "x"):
            with pytest.raises(LinkSpeedError):
                parse_source(bad)

    def test_mac_duoc_chuan_hoa_trong_bang(self):
        s = parse_source(src([sw([port(macs=("02-00-00-00-00-0A",))])]))
        assert s.switches[0].ports[0].macs == (MA,)

    def test_agent_sai(self):
        for a in ({"mac": "zz", "observed_at": NOW.isoformat(), "link_speed_mbps": 1000},
                  {"mac": MA, "observed_at": NOW.isoformat(), "link_speed_mbps": 1000, "ip": "1.1.1.1"},
                  {"mac": MA, "observed_at": NOW.isoformat(), "link_speed_mbps": True}):
            s = parse_source(src([], [a]))
            assert s.agents == [] and s.problems


# ---------------------------------------------------------------- dich vu dau-cuoi
def env(tmp_path, data=None, scans=1, params=None, allow_network=False, adapter=None, allowed=()):
    store = JsonStore(str(tmp_path / "d"))
    reg = SubnetRegistry(store)
    s = reg.add("10.99.0.0/24", "T")
    disc = DiscoveryScanner(reg, store, FixtureAdapter.from_file(DISC_FIX))
    for _ in range(scans):
        disc.run_scan(s.subnet_id)
    ad = adapter or (FixtureSpeedAdapter(data) if data is not None else FixtureSpeedAdapter.from_file(LS_FIX))
    return store, reg, s, LinkSpeedService(reg, store, ad, params, allow_network, allowed)


def devs(rec):
    return {d["ip"]: d for d in rec["devices"]}


class TestServiceWithSampleData:
    def test_ket_qua_mau_dung(self, tmp_path):
        _, _, s, sv = env(tmp_path)
        rec = sv.run(s.subnet_id, NOW)
        d = devs(rec)
        assert (d["10.99.0.10"]["speed_mbps"], d["10.99.0.10"]["group"]) == (1000, "1000")
        assert (d["10.99.0.11"]["speed_mbps"], d["10.99.0.11"]["group"]) == (100, "100")
        assert d["10.99.0.12"]["unknown_reason"] == "PORT_MULTI_MAC"
        assert d["10.99.0.13"]["unknown_reason"] == "NO_MAC"
        assert d["10.99.0.14"]["unknown_reason"] == "PORT_ROLE_UPLINK" and d["10.99.0.14"]["speed_mbps"] is None   # agent co nhung khong dung
        assert (d["10.99.0.20"]["speed_mbps"], d["10.99.0.20"]["group"]) == (2500, "OTHER")
        assert rec["summary"]["total"] == 6 == sum(rec["summary"]["by_group"].values())
        assert rec["summary"]["by_group"] == {"10": 0, "100": 1, "1000": 1, "OTHER": 1, "UNKNOWN": 3}

    def test_ghi_du_nguon_thoi_diem_kieu_gan_ly_do(self, tmp_path):
        _, _, s, sv = env(tmp_path)
        d = devs(sv.run(s.subnet_id, NOW))
        for ip, x in d.items():
            if x["speed_mbps"] is not None:
                assert x["source"] and x["observed_at"] and x["attribution_kind"] and x["unknown_reason"] is None
            else:
                assert x["unknown_reason"] and x["source"] is None and x["attribution_kind"] is None

    def test_chi_thiet_bi_active_hoac_likely_duoc_xet(self, tmp_path):
        _, _, s, sv = env(tmp_path)
        rec = sv.run(s.subnet_id, NOW)
        assert all(x["ip"] in ("10.99.0.10", "10.99.0.11", "10.99.0.12", "10.99.0.13", "10.99.0.14", "10.99.0.20") for x in rec["devices"])

    def test_ip_conflict_khong_gan_toc_do(self, tmp_path):
        _, _, s, sv = env(tmp_path, scans=3)
        d = devs(sv.run(s.subnet_id, NOW))
        assert d["10.99.0.15"]["unknown_reason"] == "IP_CONFLICT_MULTI_MAC" and d["10.99.0.15"]["speed_mbps"] is None

    def test_thoi_diem_tuong_lai_bi_loai(self, tmp_path):
        data = json.load(open(LS_FIX))
        data["switches"][0]["observed_at"] = (NOW + timedelta(hours=2)).isoformat()
        _, _, s, sv = env(tmp_path, data)
        rec = sv.run(s.subnet_id, NOW)
        assert any("tuong lai" in x for x in rec["source_problems"])
        assert devs(rec)["10.99.0.10"]["unknown_reason"] == "MAC_NOT_FOUND" or devs(rec)["10.99.0.10"]["speed_mbps"] is None

    def test_mac_dung_chung_nhieu_ip(self, tmp_path):
        store, reg, s, sv = env(tmp_path)
        name = "scans_" + s.subnet_id
        d = store.read(name)
        rec = d["scans"][-1]
        for r in rec["results"]:
            if r["ip"] == "10.99.0.11":
                r["macs"] = ["02:00:00:00:00:0a"]
                r["mac"] = "02:00:00:00:00:0a"
        store.write(name, d)
        out = devs(sv.run(s.subnet_id, NOW))
        assert "MAC_SHARED_BY_MULTIPLE_IPS" in out["10.99.0.10"]["flags"] and "MAC_SHARED_BY_MULTIPLE_IPS" in out["10.99.0.11"]["flags"]

    def test_du_lieu_luu_khong_co_truong_luu_luong_hay_nhay_cam(self, tmp_path):
        store, _, s, sv = env(tmp_path)
        sv.run(s.subnet_id, NOW)
        text = open(os.path.join(str(tmp_path / "d"), "linkspeed_%s.json" % s.subnet_id), encoding="utf-8").read().lower()
        for w in ("octet", "rx_", "tx_", "bytes", "utiliz", "download", "upload", "traffic", "password", "community", "secret", "token"):
            assert w not in text, w

    def test_ban_ghi_giu_khoa_cong_de_noi_traffic_sau_nay(self, tmp_path):
        _, _, s, sv = env(tmp_path)
        d = devs(sv.run(s.subnet_id, NOW))["10.99.0.10"]
        assert d["switch_id"] == "sw-mau-1" and d["port_ifindex"] == 1


class TestHistoryAndLastKnown:
    def test_lich_su_cat_va_last_known(self, tmp_path):
        data = json.load(open(LS_FIX))
        store, reg, s, sv = env(tmp_path, data, params=LinkSpeedParams(history_keep=2))
        sv.run(s.subnet_id, NOW)
        # lan 2: bang MAC khong doc duoc -> Unknown, nhung ghi nhan toc do truoc do (last_known)
        data["switches"][0]["mac_table_ok"] = False
        r2 = sv.run(s.subnet_id, NOW + timedelta(minutes=5))
        d = devs(r2)["10.99.0.10"]
        assert d["speed_mbps"] is None and d["unknown_reason"] == "MAC_TABLE_NOT_READ" and d["group"] == "UNKNOWN"
        assert d["last_known"]["speed_mbps"] == 1000
        sv.run(s.subnet_id, NOW + timedelta(minutes=10))
        assert len(SVC.read_snapshots(store, s.subnet_id)) == 2

    def test_last_known_hong_bi_bo_qua(self):
        snaps = [{"devices": [{"mac": MA, "speed_mbps": "1000", "observed_at": "x"}, {"mac": MA, "speed_mbps": True, "observed_at": NOW.isoformat()},
                              {"mac": MB, "speed_mbps": 100, "observed_at": "2026-01-01"}, 5, None]}, 7, {"devices": 5}]
        assert SVC._last_known(snaps) == {}

    def test_thoi_diem_khong_tang_khong_ghi(self, tmp_path):
        store, _, s, sv = env(tmp_path)
        sv.run(s.subnet_id, NOW)
        with pytest.raises(LinkSpeedError):
            sv.run(s.subnet_id, NOW)
        with pytest.raises(LinkSpeedError):
            sv.run(s.subnet_id, NOW - timedelta(minutes=1))
        assert len(SVC.read_snapshots(store, s.subnet_id)) == 1

    def test_thoi_diem_khong_mui_gio(self, tmp_path):
        _, _, s, sv = env(tmp_path)
        with pytest.raises(LinkSpeedError):
            sv.run(s.subnet_id, datetime(2026, 12, 12, 13, 40))


class TestSafety:
    def test_chua_co_discovery_thi_khong_ghi(self, tmp_path):
        store, _, s, sv = env(tmp_path, scans=0)
        with pytest.raises(LinkSpeedError):
            sv.run(s.subnet_id, NOW)
        assert store.read("linkspeed_" + s.subnet_id) is None

    def test_lich_su_hong_dung_khong_ghi_de(self, tmp_path):
        _, _, s, sv = env(tmp_path)
        path = tmp_path / "d" / ("linkspeed_%s.json" % s.subnet_id)
        path.write_text("{hong", encoding="utf-8")
        before = path.read_bytes()
        with pytest.raises(LinkSpeedError):
            sv.run(s.subnet_id, NOW)
        assert path.read_bytes() == before

    def test_lich_su_sai_cau_truc(self, tmp_path):
        store, _, s, sv = env(tmp_path)
        store.write("linkspeed_" + s.subnet_id, {"snapshots": "x"})
        with pytest.raises(LinkSpeedError):
            sv.run(s.subnet_id, NOW)

    def test_ghi_that_bai_giu_lich_su_cu(self, tmp_path, monkeypatch):
        _, _, s, sv = env(tmp_path)
        sv.run(s.subnet_id, NOW)
        path = tmp_path / "d" / ("linkspeed_%s.json" % s.subnet_id)
        before = path.read_bytes()
        monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(Exception):
            sv.run(s.subnet_id, NOW + timedelta(minutes=1))
        monkeypatch.undo()
        assert path.read_bytes() == before

    def test_nguon_nem_loi_khong_ghi(self, tmp_path):
        class Boom(SpeedAdapter):
            name = "boom"
            requires_network = False

            def read(self):
                raise ValueError("noi bo")
        store, _, s, sv = env(tmp_path, adapter=Boom())
        with pytest.raises(LinkSpeedError):
            sv.run(s.subnet_id, NOW)
        assert store.read("linkspeed_" + s.subnet_id) is None

    def test_nguon_tra_ve_sai_kieu(self, tmp_path):
        class Bad(SpeedAdapter):
            name = "bad"
            requires_network = False

            def read(self):
                return {"a": 1}
        _, _, s, sv = env(tmp_path, adapter=Bad())
        with pytest.raises(LinkSpeedError):
            sv.run(s.subnet_id, NOW)


class TestNetworkIsolation:
    class Net(SpeedAdapter):
        name = "snmp_gia"
        requires_network = True
        called = 0

        def read(self):
            type(self).called += 1
            raise AssertionError("khong duoc goi")

    def test_adapter_mang_bi_chan_khi_thieu_khoa(self, tmp_path):
        self.Net.called = 0
        for allow, allowed in ((False, ("snmp_gia",)), (True, ())):
            _, _, s, sv = env(tmp_path / str(allow), adapter=self.Net(), allow_network=allow, allowed=allowed)
            with pytest.raises(AdapterBlocked):
                sv.run(s.subnet_id, NOW)
        assert self.Net.called == 0

    def test_adapter_khong_khai_bao_requires_network(self, tmp_path):
        class NoDecl(SpeedAdapter):
            name = "x"

            def read(self):
                raise AssertionError
        _, _, s, sv = env(tmp_path, adapter=NoDecl(), allow_network=True, allowed=("x",))
        with pytest.raises(AdapterBlocked):
            sv.run(s.subnet_id, NOW)

    def test_fixture_khong_cham_mang_hay_tien_trinh(self, tmp_path, monkeypatch):
        def boom(*a, **k):
            raise AssertionError("cham mang/tien trinh")
        for mod, names in ((socket, ("socket", "create_connection", "getaddrinfo")), (subprocess, ("Popen", "run")), (os, ("system",))):
            for n in names:
                monkeypatch.setattr(mod, n, boom)
        _, _, s, sv = env(tmp_path)
        rec = sv.run(s.subnet_id, NOW)
        assert rec["collector"] == "fixture" and rec["collector_requires_network"] is False
        R.build_report(sv._store, s.subnet_id, NOW)

    def test_module_khai_bao_va_chay_khi_allow_network_false(self):
        assert SVC.MODULE_SPEC.network_access is False and FixtureSpeedAdapter.requires_network is False
        cfg = C.parse_config({"allow_network": False, "modules": {"linkspeed": {"enabled": True}}})
        r = ModuleRegistry(cfg, logging.getLogger("lnm_ls_reg"))
        r.register(SVC.MODULE_SPEC)
        r.start_all()
        assert r.state("linkspeed") == ModuleState.RUNNING
        r.stop_all()


# ---------------------------------------------------------------- bao cao
class TestReport:
    def _rep(self, tmp_path, now=NOW, **kw):
        store, _, s, sv = env(tmp_path, **kw)
        sv.run(s.subnet_id, NOW)
        return store, s, R.build_report(store, s.subnet_id, now)

    def test_tong_cac_nhom_bang_tong_thiet_bi(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        assert sum(rep["by_group"].values()) == rep["total"] == len(rep["rows"]) == 6
        assert set(rep["by_group"]) == {"10", "100", "1000", "OTHER", "UNKNOWN"}
        assert sum(rep["current_by_group"].values()) + rep["stale_count"] == rep["total"]

    def test_du_lieu_cu_danh_dau_stale_khong_hien_thi_nhu_hien_tai(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        row = {r["ip"]: r for r in rep["rows"]}
        assert row["10.99.0.20"]["freshness"] == "STALE" and row["10.99.0.20"]["age_minutes"] == 30.0
        assert row["10.99.0.20"]["map_label"].endswith("(cũ)")
        assert row["10.99.0.10"]["freshness"] == "CURRENT"
        assert rep["stale_count"] == 1 and rep["current_by_group"]["OTHER"] == 0 and rep["by_group"]["OTHER"] == 1

    def test_cu_tinh_theo_thoi_diem_xem(self, tmp_path):
        _, _, rep = self._rep(tmp_path, now=NOW + timedelta(minutes=20))
        row = {r["ip"]: r for r in rep["rows"]}
        assert row["10.99.0.10"]["freshness"] == "STALE" and rep["stale_count"] == 5   # 5 thiet bi co thoi diem quan sat

    def test_nguong_cau_hinh_duoc(self, tmp_path):
        store, s, _ = self._rep(tmp_path)
        rep = R.build_report(store, s.subnet_id, NOW, LinkSpeedParams(stale_after_minutes=60))
        assert rep["stale_count"] == 0

    def test_lich_su_khong_bi_xoa_khi_cu(self, tmp_path):
        store, s, _ = self._rep(tmp_path)
        R.build_report(store, s.subnet_id, NOW + timedelta(days=3))
        assert len(SVC.read_snapshots(store, s.subnet_id)) == 1

    def test_loc(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        assert [r["ip"] for r in R.filter_rows(rep["rows"], group="1000")] == ["10.99.0.10"]
        assert [r["ip"] for r in R.filter_rows(rep["rows"], group="OTHER")] == ["10.99.0.20"]
        assert len(R.filter_rows(rep["rows"], group="UNKNOWN")) == 3
        assert [r["ip"] for r in R.filter_rows(rep["rows"], stale=True)] == ["10.99.0.20"]
        assert [r["ip"] for r in R.filter_rows(rep["rows"], reason="NO_MAC")] == ["10.99.0.13"]
        with pytest.raises(LinkSpeedError):
            R.filter_rows(rep["rows"], group="2500")

    def test_csv_cot_va_chong_cong_thuc(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        rep["rows"][0]["hostnames"] = ["=HYPERLINK(\"x\")"]
        rows = list(csv.reader(io.StringIO(R.to_csv(rep))))
        assert rows[0] == R.COLUMNS and len(rows) == 7 and all(len(r) == len(R.COLUMNS) for r in rows)
        assert "'=HYPERLINK" in R.to_csv(rep)
        assert not any(c in " ".join(R.COLUMNS) for c in ("octet", "traffic", "download", "upload"))

    def test_json_va_ghi_chu(self, tmp_path):
        _, _, rep = self._rep(tmp_path)
        data = json.loads(R.to_json(rep))
        assert "KHONG phai luu luong" in data["note"]

    def test_xuat_tep(self, tmp_path):
        store, s, _ = self._rep(tmp_path)
        out = tmp_path / "out"
        p1 = R.export(store, s.subnet_id, NOW, str(out), "csv")
        p2 = R.export(store, s.subnet_id, NOW, str(out), "json")
        assert os.path.isfile(p1) and os.path.isfile(p2) and sorted(os.listdir(out)) == sorted([os.path.basename(p1), os.path.basename(p2)])
        with pytest.raises(LinkSpeedError):
            R.export(store, s.subnet_id, NOW, str(out), "xlsx")

    def test_khong_co_anh_chup(self, tmp_path):
        store, _, s, _ = env(tmp_path)
        with pytest.raises(LinkSpeedError):
            R.build_report(store, s.subnet_id, NOW)

    @pytest.mark.parametrize("mut", [
        lambda d: d.update(group="XYZ"), lambda d: d.update(speed_mbps="1000"), lambda d: d.update(speed_mbps=-5),
        lambda d: d.update(speed_mbps=None, group="1000"), lambda d: d.update(observed_at="rac"),
        lambda d: d.update(ip=5), lambda d: d.update(unknown_reason=None, speed_mbps=None, group="UNKNOWN"),
    ])
    def test_anh_chup_hong_bao_loi(self, tmp_path, mut):
        store, _, s, sv = env(tmp_path)
        sv.run(s.subnet_id, NOW)
        name = "linkspeed_" + s.subnet_id
        d = store.read(name)
        mut(d["snapshots"][-1]["devices"][0])
        store.write(name, d)
        with pytest.raises(LinkSpeedError):
            R.build_report(store, s.subnet_id, NOW)

    def test_thoi_diem_xem_khong_mui_gio(self, tmp_path):
        store, s, _ = self._rep(tmp_path)
        with pytest.raises(LinkSpeedError):
            R.build_report(store, s.subnet_id, datetime(2026, 12, 12, 13, 40))


# ---------------------------------------------------------------- pham vi switch lien quan (chinh 12/12 13:46)
def scoped(ports, sid, cidrs=None, ok=True, at=NOW - timedelta(minutes=2)):
    x = sw(ports, sid=sid, ok=ok, at=at)
    if cidrs is not None:
        x["scope_cidrs"] = cidrs
    return x


class TestPartialCoverage:
    def test_thieu_du_lieu_khong_gan_ke_ca_khi_co_dung_mot_cong_access(self):
        good = sw([port()], sid="a")
        for others in ([sw([], sid="b", ok=False)], [sw([port(2, macs=(MB,))], sid="b", ok=False)]):
            r = attr(src([good] + others, [agent()]))
            assert r["speed_mbps"] is None and r["group"] == "UNKNOWN" and r["attribution_kind"] is None
            assert r["unknown_reason"] == "MAC_TABLE_NOT_READ" and "PARTIAL_SWITCH_COVERAGE" in r["flags"]
            assert r["source"] is None and r["port_ifindex"] is None

    def test_agent_khong_duoc_vuot_qua_khi_con_switch_chua_doc(self):
        # ca khi tat ca switch lien quan deu loi, ca khi chi mot
        assert attr(src([sw([port()], ok=False)], [agent()]))["speed_mbps"] is None
        assert attr(src([sw([port()]), sw([port(2, macs=(MB,))], sid="b", ok=False)], [agent(speed=100)]))["speed_mbps"] is None

    def test_toan_bo_switch_doc_duoc_thi_gan_binh_thuong(self):
        r = attr(src([sw([port()], sid="a"), sw([port(2, macs=(MB,))], sid="b")]))
        assert r["speed_mbps"] == 1000 and "PARTIAL_SWITCH_COVERAGE" not in r["flags"]

    def test_con_switch_doc_loi_nhung_chua_biet_thiet_bi_o_dau(self):
        r = attr(src([sw([port(macs=(MB,))]), sw([], sid="b", ok=False)]))
        assert r["unknown_reason"] == "MAC_TABLE_NOT_READ"

    def test_cac_ly_do_doc_lap_voi_vung_phu_van_giu_nguyen(self):
        bad = sw([], sid="b", ok=False)
        assert attr(src([sw([port()]), bad]), macs=())["unknown_reason"] == "NO_MAC"
        assert attr(src([sw([port()]), bad]), macs=(MA, MB))["unknown_reason"] == "IP_CONFLICT_MULTI_MAC"
        assert attr(src([sw([port()]), bad], inter=[MA]))["unknown_reason"] == "INTERMEDIATE_DEVICE"

    def test_unread_extra_chan_viec_gan(self):
        s = parse_source(src([sw([port()])]))
        r = AT.attribute("10.99.0.10", [MA], [], s.switches, [], frozenset(), P, unread_extra=1)
        assert r["speed_mbps"] is None and r["unknown_reason"] == "MAC_TABLE_NOT_READ" and "PARTIAL_SWITCH_COVERAGE" in r["flags"]
        assert AT.attribute("10.99.0.10", [MA], [], s.switches, [], frozenset(), P, unread_extra=0)["speed_mbps"] == 1000
        r0 = AT.attribute("10.99.0.10", [MA], [], [], [agent_read()], frozenset(), P, unread_extra=1)
        assert r0["speed_mbps"] is None and r0["unknown_reason"] == "MAC_TABLE_NOT_READ"


def agent_read():
    return parse_source(src([], [agent()])).agents[0]


class TestScopeInService:
    def _data(self, bad_scope):
        return src([scoped([port()], "in1", ["10.99.0.0/24"]),
                    scoped([port(2, macs=(MB,))], "other", bad_scope, ok=False)])

    def test_switch_ngoai_pham_vi_loi_khong_chan_gan(self, tmp_path):
        data = self._data(["10.50.0.0/24"])
        _, _, s, sv = env(tmp_path, data)
        rec = sv.run(s.subnet_id, NOW)
        d = devs(rec)["10.99.0.10"]
        assert d["speed_mbps"] == 1000 and "PARTIAL_SWITCH_COVERAGE" not in d["flags"]
        assert rec["switch_scope"] == {"in_scope_valid": 1, "in_scope_unread": 0, "out_of_scope_ignored": 1}

    def test_switch_lien_quan_loi_thi_unknown_ca_subnet(self, tmp_path):
        _, _, s, sv = env(tmp_path, self._data(["10.99.0.0/24"]))
        rec = sv.run(s.subnet_id, NOW)
        d = devs(rec)["10.99.0.10"]
        assert d["speed_mbps"] is None and d["unknown_reason"] == "MAC_TABLE_NOT_READ" and "PARTIAL_SWITCH_COVERAGE" in d["flags"]
        assert all(x["speed_mbps"] is None for x in rec["devices"])
        assert rec["summary"]["by_group"]["UNKNOWN"] == rec["summary"]["total"] == sum(rec["summary"]["by_group"].values())
        assert rec["switch_scope"]["in_scope_unread"] == 1

    def test_khong_khai_bao_pham_vi_coi_la_lien_quan(self, tmp_path):
        data = src([sw([port()], sid="a"), sw([], sid="b", ok=False)])
        _, _, s, sv = env(tmp_path, data)
        assert devs(sv.run(s.subnet_id, NOW))["10.99.0.10"]["speed_mbps"] is None

    def test_pham_vi_chong_lan_mot_phan_van_lien_quan(self, tmp_path):
        data = src([scoped([port()], "a"), scoped([], "b", ["10.99.0.0/16"], ok=False)])
        _, _, s, sv = env(tmp_path, data)
        assert devs(sv.run(s.subnet_id, NOW))["10.99.0.10"]["speed_mbps"] is None

    def test_switch_hong_cau_truc_trong_pham_vi_la_chua_doc(self, tmp_path):
        bad = scoped([port()], "bad", ["10.99.0.0/24"])
        bad["ports"][0]["in_octets"] = 5
        _, _, s, sv = env(tmp_path, src([scoped([port()], "a"), bad]))
        rec = sv.run(s.subnet_id, NOW)
        assert devs(rec)["10.99.0.10"]["speed_mbps"] is None and rec["switch_scope"]["in_scope_unread"] == 1

    def test_switch_hong_ngoai_pham_vi_bi_bo_qua(self, tmp_path):
        bad = scoped([port()], "bad", ["10.50.0.0/24"])
        bad["ports"][0]["in_octets"] = 5
        _, _, s, sv = env(tmp_path, src([scoped([port()], "a"), bad]))
        rec = sv.run(s.subnet_id, NOW)
        assert devs(rec)["10.99.0.10"]["speed_mbps"] == 1000 and rec["switch_scope"]["out_of_scope_ignored"] == 1

    def test_switch_hong_khong_doc_duoc_pham_vi_coi_la_lien_quan(self, tmp_path):
        bad = scoped([port()], "bad", ["khong-phai-cidr"])
        _, _, s, sv = env(tmp_path, src([scoped([port()], "a"), bad]))
        assert devs(sv.run(s.subnet_id, NOW))["10.99.0.10"]["speed_mbps"] is None

    def test_switch_lien_quan_o_tuong_lai_la_chua_doc(self, tmp_path):
        fut = scoped([port()], "fut", ["10.99.0.0/24"], at=NOW + timedelta(hours=3))
        _, _, s, sv = env(tmp_path, src([scoped([port()], "a"), fut]))
        rec = sv.run(s.subnet_id, NOW)
        assert devs(rec)["10.99.0.10"]["speed_mbps"] is None and any("tuong lai" in x for x in rec["source_problems"])

    def test_switch_tuong_lai_ngoai_pham_vi_khong_chan(self, tmp_path):
        fut = scoped([port()], "fut", ["10.50.0.0/24"], at=NOW + timedelta(hours=3))
        _, _, s, sv = env(tmp_path, src([scoped([port()], "a"), fut]))
        assert devs(sv.run(s.subnet_id, NOW))["10.99.0.10"]["speed_mbps"] == 1000

    def test_agent_khong_vuot_qua_trong_dich_vu(self, tmp_path):
        data = src([scoped([port(macs=(MB,))], "a"), scoped([], "b", ok=False)], [agent()])
        _, _, s, sv = env(tmp_path, data)
        d = devs(sv.run(s.subnet_id, NOW))["10.99.0.10"]
        assert d["speed_mbps"] is None and d["attribution_kind"] is None and d["unknown_reason"] == "MAC_TABLE_NOT_READ"

    def test_bao_cao_khi_thieu_du_lieu_chi_co_unknown_voi_ly_do(self, tmp_path):
        store, _, s, sv = env(tmp_path, self._data(["10.99.0.0/24"]))
        sv.run(s.subnet_id, NOW)
        rep = R.build_report(store, s.subnet_id, NOW)
        assert rep["by_group"]["UNKNOWN"] == rep["total"] and all(r["unknown_reason"] for r in rep["rows"] if r["mac"])
        assert all(r["speed_mbps"] is None for r in rep["rows"])

    @pytest.mark.parametrize("bad", [[], "10.99.0.0/24", [5], ["10.99.0.1/24"], ["::/0"], [None]])
    def test_pham_vi_sai_loai_switch(self, bad):
        x = sw([port()])
        x["scope_cidrs"] = bad
        s = parse_source(src([x]))
        assert s.switches == [] and len(s.invalid_switches) == 1

    def test_pham_vi_dung_duoc_chuan_hoa(self):
        x = sw([port()])
        x["scope_cidrs"] = ["10.99.0.0/24", "10.1.0.0/16"]
        assert parse_source(src([x])).switches[0].scope_cidrs == ("10.99.0.0/24", "10.1.0.0/16")
