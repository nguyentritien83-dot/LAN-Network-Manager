"""Kiem thu B2: phan loai IP, adapter, quet dau-cuoi voi du lieu mau."""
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

from lnm.core import config as C                                   # noqa: E402
from lnm.core.registry import ModuleRegistry, ModuleState          # noqa: E402
from lnm.modules.discovery import classifier as K                  # noqa: E402
from lnm.modules.discovery import history as H                     # noqa: E402
from lnm.modules.discovery import scanner as SC                    # noqa: E402
from lnm.modules.discovery.adapters import AdapterPolicy, FixtureAdapter, ProbeAdapter   # noqa: E402
from lnm.modules.discovery.models import (AdapterBlocked, ArpState, DiscoveryError, DiscoveryParams,  # noqa: E402
                                          HistoryUnreadable, IcmpState, IpStatus, Observation, ScanInput)
from lnm.modules.subnets.subnets import SubnetRegistry             # noqa: E402
from lnm.storage.json_store import JsonStore                       # noqa: E402

FIXTURE = os.path.join(ROOT, "fixtures", "discovery_scans_10_99_0_0_24.json")
TZ = timezone(timedelta(hours=7))
IP = "10.99.0.50"
P = DiscoveryParams()


def O(icmp="NO_REPLY", arp="NO_ENTRY", mac=None, host=None, unspec=False, ip=IP):
    return Observation(ip=ip, icmp=IcmpState(icmp), arp=ArpState(arp), mac=mac, hostname=host, arp_unspecified=unspec)


M1, M2 = "02:00:00:00:00:01", "02:00:00:00:00:02"


def cls(obs, complete=True, arp=True, views=(), started=None):
    started = started or datetime(2026, 12, 10, 8, 0, tzinfo=TZ)
    return K.classify_ip(IP, K.merge(obs), complete, arp, started, list(views), P)


def rec(i, ev=False, complete=True, arp=True, probe_ok=True, hours=None, status=None, cidr="10.99.0.0/24"):
    """Ban ghi lich su hop le cho IP; moi ban ghi cach nhau 24h (hoac `hours`)."""
    t = datetime(2026, 12, 1, 8, 0, tzinfo=TZ) + timedelta(hours=hours if hours is not None else 24 * i)
    st = status or ("ACTIVE" if ev else "UNKNOWN")
    r = {"ip": IP, "status": st, "probe_ok": probe_ok, "macs": [],
         "evidence": [{"kind": "icmp", "strength": "strong"}] if ev else []}
    return {"scan_id": "s%d" % i, "cidr": cidr, "started_at": t.isoformat(), "finished_at": (t + timedelta(minutes=1)).isoformat(),
            "complete": complete, "arp_available": arp, "results": [r]}


def views_of(records):
    return H.annotate_history(records, "10.99.0.0/24")


class TestClassifyCurrentScan:
    def test_icmp_im_lang_arp_active_la_active_medium(self):
        r = cls([O("NO_REPLY", "ACTIVE_REPLY", M1)])
        assert (r["status"], r["confidence"]) == ("ACTIVE", "MEDIUM")

    def test_icmp_va_arp_active_la_active_high(self):
        r = cls([O("REPLY", "ACTIVE_REPLY", M1)])
        assert (r["status"], r["confidence"]) == ("ACTIVE", "HIGH")

    def test_chi_icmp_la_active_medium(self):
        r = cls([O("REPLY", "NO_ENTRY")])
        assert (r["status"], r["confidence"]) == ("ACTIVE", "MEDIUM")

    def test_arp_bo_dem_la_bang_chung_yeu(self):
        r = cls([O("NO_REPLY", "CACHE_ONLY", M1)])
        assert (r["status"], r["confidence"]) == ("LIKELY_IN_USE", "LOW")
        assert r["evidence"] == [{"kind": "arp_cache", "strength": "weak"}]

    def test_arp_khong_ro_nguon_la_bo_dem_va_co_co(self):
        r = cls([O("NO_REPLY", "CACHE_ONLY", M1, unspec=True)])
        assert r["status"] == "LIKELY_IN_USE" and "ARP_SOURCE_UNSPECIFIED" in r["flags"]

    def test_chi_hostname_la_likely_low(self):
        r = cls([O("NO_REPLY", "NO_ENTRY", host="srv")])
        assert (r["status"], r["confidence"]) == ("LIKELY_IN_USE", "LOW")

    def test_ping_im_lang_mot_minh_khong_bao_gio_la_active_hay_free(self):
        r = cls([O("NO_REPLY", "NO_ENTRY")])
        assert r["status"] == "UNKNOWN"           # khong du lich su -> UNKNOWN, khong phai FREE

    def test_arp_khong_kha_dung_la_unknown(self):
        r = cls([O("NO_REPLY", "NOT_ATTEMPTED")], arp=False)
        assert r["status"] == "UNKNOWN" and "arp_unavailable" in r["reasons"]

    def test_quet_do_la_unknown(self):
        r = cls([O()], complete=False)
        assert r["status"] == "UNKNOWN" and "scan_incomplete" in r["reasons"]

    def test_loi_probe_icmp_la_unknown_du_quet_day_du(self):
        r = cls([O("ERROR", "NO_ENTRY")])
        assert r["status"] == "UNKNOWN" and "probe_error" in r["reasons"] and r["probe_ok"] is False

    def test_loi_probe_arp_la_unknown(self):
        r = cls([O("NO_REPLY", "ERROR")])
        assert r["status"] == "UNKNOWN" and r["probe_ok"] is False

    def test_icmp_reply_nhung_arp_loi_van_active_nhung_danh_dau_partial(self):
        r = cls([O("REPLY", "ERROR")])
        assert r["status"] == "ACTIVE" and "PROBE_PARTIAL" in r["flags"] and r["probe_ok"] is False

    def test_mac_sai_dinh_dang(self):
        r = cls([O("NO_REPLY", "ACTIVE_REPLY", "zz:zz")])
        assert "BAD_MAC" in r["flags"] and r["status"] != "ACTIVE" and r["probe_ok"] is False

    @pytest.mark.parametrize("mac", ["ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00", "01:00:5e:00:00:01", None, 5])
    def test_mac_khong_hop_le_khac(self, mac):
        assert "BAD_MAC" in cls([O("NO_REPLY", "ACTIVE_REPLY", mac)])["flags"]

    def test_khong_co_trang_thai_chac_chan_trong(self):
        assert {s.value for s in IpStatus} == {"ACTIVE", "LIKELY_IN_USE", "POSSIBLY_FREE", "UNKNOWN", "EXCLUDED"}


class TestMerge:
    def test_hai_mac_khac_nhau_la_ip_conflict_khong_chon_mac_chinh(self):
        r = cls([O("REPLY", "ACTIVE_REPLY", M1), O("REPLY", "ACTIVE_REPLY", M2)])
        assert "IP_CONFLICT" in r["flags"] and r["macs"] == [M1, M2] and r["mac"] is None

    def test_quan_sat_trung_cung_mac_khong_xung_dot(self):
        r = cls([O("REPLY", "ACTIVE_REPLY", M1), O("REPLY", "ACTIVE_REPLY", M1.upper())])
        assert "IP_CONFLICT" not in r["flags"] and r["mac"] == M1

    def test_mac_active_va_cache_khac_nhau_van_xung_dot(self):
        r = cls([O("NO_REPLY", "ACTIVE_REPLY", M1), O("NO_REPLY", "CACHE_ONLY", M2)])
        assert "IP_CONFLICT" in r["flags"] and r["macs_active"] == [M1] and r["macs_cache"] == [M2]

    def test_gop_icmp_reply_thang_error_thang_noreply(self):
        assert K.merge([O("NO_REPLY"), O("REPLY")]).icmp == "REPLY"
        assert K.merge([O("NO_REPLY"), O("ERROR")]).icmp == "ERROR"
        assert K.merge([O("NO_REPLY"), O("NO_REPLY")]).icmp == "NO_REPLY"
        assert K.merge([O("NOT_ATTEMPTED", "NOT_ATTEMPTED")]).icmp == "NOT_ATTEMPTED"

    def test_hostname_xau_bi_bo(self):
        assert K.merge([O(host="a\x00b")]).hostnames == set()
        assert K.merge([O(host="   ")]).hostnames == set()

    def test_mac_thay_doi_so_voi_lich_su(self):
        h = rec(0, ev=True)
        h["results"][0]["macs"] = [M1]
        r = cls([O("REPLY", "ACTIVE_REPLY", M2)], views=views_of([h]))
        assert "MAC_CHANGED" in r["flags"]


class TestHistoryRules:
    def _t(self, n):  # thoi diem quet hien tai sau n ban ghi cach nhau 24h
        return datetime(2026, 12, 1, 8, 0, tzinfo=TZ) + timedelta(hours=24 * n)

    def test_thay_gan_day_la_likely_low_va_khong_tu_nuoi(self):
        h = [rec(0, ev=True), rec(1)]
        r = cls([O()], views=views_of(h), started=self._t(2))
        assert (r["status"], r["reason"]) == ("LIKELY_IN_USE", "seen_recently") and r["evidence"] == []

    def test_het_cua_so_gan_day(self):
        h = [rec(0, ev=True)] + [rec(i) for i in range(1, 5)]       # 4 ban ghi sau bang chung; cua so = 4 ban ghi truoc
        r = cls([O()], views=views_of(h), started=self._t(5))
        assert r["status"] != "LIKELY_IN_USE"

    def test_5_lan_4_ngay_72h_la_possibly_free(self):
        h = [rec(i) for i in range(4)]                               # + lan hien tai = 5 lan, 4 ngay, 72h
        r = cls([O()], views=views_of(h), started=self._t(3))
        assert (r["status"], r["confidence"]) == ("POSSIBLY_FREE", "LOW")
        assert r["free_chain"] == {"scans": 5 - 1 + 1, "days": 4, "span_hours": 72.0}

    def test_5_lan_nhung_chi_2_ngay_la_unknown(self):
        h = [rec(i, hours=i * 6) for i in range(4)]                  # 0,6,12,18h; hien tai 24h => 2 ngay
        r = cls([O()], views=views_of(h), started=datetime(2026, 12, 1, 8, 0, tzinfo=TZ) + timedelta(hours=24))
        assert r["status"] == "UNKNOWN" and r["reason"] == "insufficient_history"

    def test_5_lan_3_ngay_lich_nhung_khoang_cach_duoi_72h_la_unknown(self):
        # 3 ngay lich (1,2,3/12) nhung chi cach nhau ~40h
        base = datetime(2026, 12, 1, 23, 0, tzinfo=TZ)
        offs = [0, 1, 10, 25, 30]
        h = []
        for i, o in enumerate(offs[:4]):
            x = rec(i, hours=0)
            t = base + timedelta(hours=o)
            x["started_at"], x["finished_at"] = t.isoformat(), (t + timedelta(minutes=1)).isoformat()
            h.append(x)
        cur = base + timedelta(hours=40)
        r = cls([O()], views=views_of(h), started=cur)
        assert r["free_chain"]["days"] >= 3 and r["free_chain"]["span_hours"] < 72
        assert r["status"] == "UNKNOWN"

    def test_du_72h_nhung_chi_4_lan_la_unknown(self):
        h = [rec(0, hours=0), rec(1, hours=36), rec(2, hours=60)]
        r = cls([O()], views=views_of(h), started=datetime(2026, 12, 1, 8, 0, tzinfo=TZ) + timedelta(hours=72))
        assert r["free_chain"]["scans"] == 4 and r["status"] == "UNKNOWN"

    def test_mot_lan_quet_khong_hop_le_cat_chuoi(self):
        for bad in (dict(complete=False), dict(arp=False), dict(probe_ok=False)):
            h = [rec(0), rec(1), rec(2, **bad), rec(3)]
            r = cls([O()], views=views_of(h), started=self._t(4))
            assert r["status"] == "UNKNOWN" and r["free_chain"]["scans"] == 2, bad

    def test_bang_chung_cat_chuoi(self):
        h = [rec(0), rec(1, ev=True), rec(2), rec(3), rec(4), rec(5), rec(6)]
        r = cls([O()], views=views_of(h), started=self._t(7))
        assert r["free_chain"]["scans"] == 6

    def test_chuoi_dai_hon_du_dieu_kien_van_free(self):
        h = [rec(i) for i in range(10)]
        assert cls([O()], views=views_of(h), started=self._t(10))["status"] == "POSSIBLY_FREE"

    def test_lan_hien_tai_khong_hop_le_thi_khong_free_du_lich_su_dep(self):
        h = [rec(i) for i in range(6)]
        for kw in (dict(complete=False), dict(arp=False)):
            assert cls([O()], views=views_of(h), started=self._t(6), **kw)["status"] == "UNKNOWN"
        assert cls([O("ERROR")], views=views_of(h), started=self._t(6))["status"] == "UNKNOWN"

    def test_tham_so_cau_hinh_duoc(self):
        p = DiscoveryParams(min_free_scans=2, min_free_days=1, recent_window_scans=2, history_keep=5)
        h = [rec(0, hours=0)]
        r = K.classify_ip(IP, K.merge([O()]), True, True, datetime(2026, 12, 2, 8, 0, tzinfo=TZ), views_of(h), p)
        assert r["status"] == "POSSIBLY_FREE"


class TestParams:
    def test_mac_dinh_da_duyet(self):
        assert DiscoveryParams().to_dict() == {"min_free_scans": 5, "min_free_days": 3, "recent_window_scans": 5,
                                               "history_keep": 30, "max_hosts_per_subnet": 1024, "max_probes_per_second": 10}

    @pytest.mark.parametrize("bad", [0, -1, True, 1.5, "5", None])
    def test_gia_tri_sai(self, bad):
        with pytest.raises(DiscoveryError):
            DiscoveryParams(min_free_scans=bad)

    def test_history_keep_nho_hon_can_thiet(self):
        with pytest.raises(DiscoveryError):
            DiscoveryParams(history_keep=4)

    def test_tu_dict_tu_choi_khoa_la_va_nhay_cam(self):
        for bad in ({"foo": 1}, {"snmp_community": 1}, {"password": 1}, [1]):
            with pytest.raises(DiscoveryError):
                DiscoveryParams.from_dict(bad)
        assert DiscoveryParams.from_dict({"min_free_scans": 6}).min_free_scans == 6


# ---------------------------------------------------------------- adapter va chinh sach mang
class FakeNet(ProbeAdapter):
    name = "fake_net"
    requires_network = True

    def __init__(self):
        self.called = 0

    def scan(self, subnet, ips, params):
        self.called += 1
        raise AssertionError("khong duoc goi")


class NoDecl(ProbeAdapter):
    name = "nodecl"

    def scan(self, subnet, ips, params):
        raise AssertionError("khong duoc goi")


def make_env(tmp_path, adapter, allow_network=False, allowed=(), params=None, cidr="10.99.0.0/24", exclusions=()):
    store = JsonStore(str(tmp_path))
    reg = SubnetRegistry(store)
    s = reg.add(cidr, "Test", list(exclusions))
    sc = SC.DiscoveryScanner(reg, store, adapter, params, allow_network, allowed)
    return store, reg, s, sc


class TestAdapterPolicy:
    def test_adapter_mang_bi_chan_khi_allow_network_false(self, tmp_path):
        a = FakeNet()
        _, _, s, sc = make_env(tmp_path, a, allow_network=False, allowed=("fake_net",))
        with pytest.raises(AdapterBlocked):
            sc.run_scan(s.subnet_id)
        assert a.called == 0

    def test_adapter_mang_bi_chan_khi_khong_trong_danh_sach(self, tmp_path):
        a = FakeNet()
        _, _, s, sc = make_env(tmp_path, a, allow_network=True, allowed=())
        with pytest.raises(AdapterBlocked):
            sc.run_scan(s.subnet_id)
        assert a.called == 0

    def test_adapter_mang_chi_duoc_goi_khi_du_hai_khoa(self, tmp_path):
        a = FakeNet()
        _, _, s, sc = make_env(tmp_path, a, allow_network=True, allowed=("fake_net",))
        with pytest.raises(DiscoveryError):          # duoc goi (adapter gia no, scanner boc loi) => khong ghi gi
            sc.run_scan(s.subnet_id)
        assert a.called == 1

    def test_adapter_khong_khai_bao_requires_network_bi_tu_choi(self, tmp_path):
        _, _, s, sc = make_env(tmp_path, NoDecl(), allow_network=True, allowed=("nodecl",))
        with pytest.raises(AdapterBlocked):
            sc.run_scan(s.subnet_id)

    def test_requires_network_sai_kieu(self):
        class Bad(NoDecl):
            requires_network = "no"
        with pytest.raises(AdapterBlocked):
            AdapterPolicy().check(Bad())

    def test_allow_network_phai_la_bool(self):
        with pytest.raises(AdapterBlocked):
            AdapterPolicy(allow_network="false")

    def test_fixture_adapter_khai_bao_khong_can_mang(self):
        assert FixtureAdapter.requires_network is False and FixtureAdapter.name == "fixture"

    def test_module_discovery_khong_can_quyen_mang_va_chay_voi_allow_network_false(self):
        assert SC.MODULE_SPEC.network_access is False
        cfg = C.parse_config({"allow_network": False, "modules": {"discovery": {"enabled": True}}})
        r = ModuleRegistry(cfg, logging.getLogger("lnm_disc_reg"))
        r.register(SC.MODULE_SPEC)
        r.start_all()
        assert r.state("discovery") == ModuleState.RUNNING
        r.stop_all()

    def test_fixture_khong_mo_socket_hay_tien_trinh(self, tmp_path, monkeypatch):
        def boom(*a, **k):
            raise AssertionError("chạm mạng/tiến trình")
        monkeypatch.setattr(socket, "socket", boom)
        monkeypatch.setattr(socket, "create_connection", boom)
        monkeypatch.setattr(socket, "getaddrinfo", boom)
        monkeypatch.setattr(subprocess, "Popen", boom)
        monkeypatch.setattr(subprocess, "run", boom)
        monkeypatch.setattr(os, "system", boom)
        _, _, s, sc = make_env(tmp_path, FixtureAdapter.from_file(FIXTURE), allow_network=False)
        rec_ = sc.run_scan(s.subnet_id)
        assert rec_["adapter"] == "fixture" and rec_["adapter_requires_network"] is False


class TestFixtureAdapterValidation:
    def _scan(self, **kw):
        d = {"started_at": "2026-12-01T08:00:00+07:00", "finished_at": "2026-12-01T08:01:00+07:00",
             "complete": True, "arp_available": True}
        d.update(kw)
        return d

    @pytest.mark.parametrize("patch", [
        {"started_at": "2026-12-01T08:00:00"},                     # khong mui gio
        {"complete": "true"}, {"arp_available": 1}, {"foo": 1},
        {"finished_at": "2026-11-30T08:00:00+07:00"},
        {"observations": [{"ip": "10.99.0.1", "icmp": "MAYBE", "arp": "NONE"}]},
        {"observations": [{"ip": "10.99.0.1", "icmp": "REPLY"}]},
        {"observations": [{"ip": "10.99.0.1", "icmp": "REPLY", "arp": "NONE", "x": 1}]},
        {"observations": [{"ip": "10.99.0.1", "icmp": "REPLY", "arp": "NONE", "rtt_ms": True}]},
        {"omit": "10.99.0.1"},
    ])
    def test_du_lieu_mau_sai_bi_tu_choi(self, patch):
        with pytest.raises(DiscoveryError):
            FixtureAdapter({"10.99.0.0/24": [self._scan(**patch)]})

    def test_tep_mau_sai_cau_truc(self, tmp_path):
        p = tmp_path / "f.json"
        p.write_text(json.dumps({"cidr": "10.99.0.0/24"}), encoding="utf-8")
        with pytest.raises(DiscoveryError):
            FixtureAdapter.from_file(str(p))

    def test_het_du_lieu_mau(self, tmp_path):
        a = FixtureAdapter({"10.99.0.0/24": [self._scan()]})
        _, _, s, sc = make_env(tmp_path, a)
        sc.run_scan(s.subnet_id)
        with pytest.raises(DiscoveryError):
            sc.run_scan(s.subnet_id)


# ---------------------------------------------------------------- quet dau-cuoi
def scripted(tmp_path, scans, **kw):
    return make_env(tmp_path, FixtureAdapter({"10.99.0.0/24": scans}), **kw)


def S(day, hour=8, **kw):
    t = datetime(2026, 12, day, hour, 0, tzinfo=TZ)
    d = {"started_at": t.isoformat(), "finished_at": (t + timedelta(minutes=2)).isoformat(), "complete": True,
         "arp_available": True, "default": {"icmp": "NO_REPLY", "arp": "NONE"}}
    d.update(kw)
    return d


def by_ip(record):
    return {r["ip"]: r for r in record["results"]}


class TestScannerWithSampleData:
    def _run_all(self, tmp_path):
        store, reg, s, sc = make_env(tmp_path, FixtureAdapter.from_file(FIXTURE))
        return [sc.run_scan(s.subnet_id) for _ in range(7)], sc, s, store

    def test_bay_lan_quet_mau_cho_ket_qua_dung(self, tmp_path):
        recs, _, _, _ = self._run_all(tmp_path)
        r1, r3, r5, r6, r7 = by_ip(recs[0]), by_ip(recs[2]), by_ip(recs[4]), by_ip(recs[5]), by_ip(recs[6])
        assert (r1["10.99.0.10"]["status"], r1["10.99.0.10"]["confidence"]) == ("ACTIVE", "HIGH")
        assert (r1["10.99.0.11"]["status"], r1["10.99.0.11"]["confidence"]) == ("ACTIVE", "MEDIUM")   # ping im, ARP active
        assert r1["10.99.0.12"]["status"] == "LIKELY_IN_USE"                                          # chi bo dem
        assert r1["10.99.0.13"]["status"] == "LIKELY_IN_USE"                                          # chi hostname
        assert "IP_CONFLICT" in r3["10.99.0.15"]["flags"] and r3["10.99.0.15"]["mac"] is None
        assert len(r3["10.99.0.15"]["macs"]) == 2
        assert "MAC_CHANGED" in r5["10.99.0.14"]["flags"]
        assert r5["10.99.0.30"]["status"] == "UNKNOWN" and "probe_error" in r5["10.99.0.30"]["reasons"]
        # .99 khong bao gio co bang chung: lan 5 = 5 lan, 4 ngay, dung 72h -> POSSIBLY_FREE
        assert (r5["10.99.0.99"]["status"], r5["10.99.0.99"]["free_chain"]["scans"]) == ("POSSIBLY_FREE", 5)
        assert recs[3]["results"] and by_ip(recs[3])["10.99.0.99"]["status"] == "UNKNOWN"             # lan 4 chua du
        # lan 6: khong co ARP -> UNKNOWN, cat chuoi
        assert r6["10.99.0.99"]["status"] == "UNKNOWN" and "arp_unavailable" in r6["10.99.0.99"]["reasons"]
        # lan 7: chuoi bi cat boi lan 6 -> khong du lich su
        assert r7["10.99.0.99"]["status"] == "UNKNOWN" and r7["10.99.0.99"]["reason"] == "insufficient_history"

    def test_ip_ngoai_subnet_bi_bo_va_dem(self, tmp_path):
        recs, _, _, _ = self._run_all(tmp_path)
        assert recs[2]["stats"]["ignored_out_of_subnet"] == 1
        assert "10.99.1.5" not in by_ip(recs[2])

    def test_moi_ban_ghi_co_du_5_trang_thai_va_tong_dung(self, tmp_path):
        recs, _, _, _ = self._run_all(tmp_path)
        for r in recs:
            assert set(r["summary"]) == {s.value for s in IpStatus}
            assert sum(r["summary"].values()) == len(r["results"]) == 254

    def test_bang_chung_ip_gan_dung_ip(self, tmp_path):
        recs, _, _, _ = self._run_all(tmp_path)
        assert all(not r["evidence"] for r in recs[0]["results"] if r["ip"] in ("10.99.0.99", "10.99.0.100"))

    def test_params_duoc_truyen_cho_adapter_va_ghi_vao_ban_ghi(self, tmp_path):
        a = FixtureAdapter.from_file(FIXTURE)
        p = DiscoveryParams(max_probes_per_second=7)
        _, _, s, sc = make_env(tmp_path, a, params=p)
        r = sc.run_scan(s.subnet_id)
        assert a.calls[0]["params"]["max_probes_per_second"] == 7 and r["params_used"]["max_probes_per_second"] == 7

    def test_ip_loai_tru_khong_duoc_quet_va_la_excluded(self, tmp_path):
        a = FixtureAdapter({"10.99.0.0/24": [S(1, observations=[{"ip": "10.99.0.5", "icmp": "REPLY", "arp": "NONE"}])]})
        _, _, s, sc = make_env(tmp_path, a, exclusions=["10.99.0.5"])
        r = sc.run_scan(s.subnet_id)
        assert a.calls[0]["ip_count"] == 253
        assert by_ip(r)["10.99.0.5"]["status"] == "EXCLUDED" and by_ip(r)["10.99.0.5"]["evidence"] == []
        assert r["stats"]["ignored_excluded"] == 1 and r["summary"]["EXCLUDED"] == 1

    def test_ip_thieu_quan_sat_la_not_attempted_va_quet_khong_day_du(self, tmp_path):
        _, _, s, sc = scripted(tmp_path, [S(1, omit=["10.99.0.7"])])
        r = sc.run_scan(s.subnet_id)
        x = by_ip(r)["10.99.0.7"]
        assert r["complete"] is False and r["stats"]["missing_observations"] == 1
        assert x["icmp_state"] == "NOT_ATTEMPTED" and x["status"] == "UNKNOWN"
        assert by_ip(r)["10.99.0.8"]["status"] == "UNKNOWN" and "scan_incomplete" in by_ip(r)["10.99.0.8"]["reasons"]

    def test_quan_sat_trung_duoc_dem_va_giu_moi_mac(self, tmp_path):
        obs = [{"ip": "10.99.0.9", "icmp": "REPLY", "arp": "ACTIVE", "mac": M1},
               {"ip": "10.99.0.9", "icmp": "REPLY", "arp": "ACTIVE", "mac": M2}]
        _, _, s, sc = scripted(tmp_path, [S(1, observations=obs)])
        r = sc.run_scan(s.subnet_id)
        assert r["stats"]["duplicate_observations"] == 1 and by_ip(r)["10.99.0.9"]["macs"] == [M1, M2]

    def test_lich_su_cat_con_history_keep(self, tmp_path):
        p = DiscoveryParams(history_keep=6)
        scans = [S(1 + i) for i in range(9)]
        store, _, s, sc = scripted(tmp_path, scans, params=p)
        for _ in range(9):
            sc.run_scan(s.subnet_id)
        data = store.read("scans_" + s.subnet_id)
        assert len(data["scans"]) == 6 and data["scans"][-1]["started_at"].startswith("2026-12-09")
        assert data["scans"][0]["started_at"].startswith("2026-12-04")

    def test_latest(self, tmp_path):
        _, _, s, sc = scripted(tmp_path, [S(1), S(2)])
        assert sc.latest(s.subnet_id) is None
        sc.run_scan(s.subnet_id)
        sc.run_scan(s.subnet_id)
        assert sc.latest(s.subnet_id)["started_at"].startswith("2026-12-02")


class TestScannerSafety:
    def test_lich_su_hong_dung_quet_va_khong_ghi_de(self, tmp_path):
        store, _, s, sc = scripted(tmp_path, [S(1)])
        path = tmp_path / ("scans_%s.json" % s.subnet_id)
        path.write_text("{khong phai json", encoding="utf-8")
        before = path.read_bytes()
        with pytest.raises(HistoryUnreadable):
            sc.run_scan(s.subnet_id)
        assert path.read_bytes() == before

    def test_lich_su_sai_cau_truc_dung_quet(self, tmp_path):
        store, _, s, sc = scripted(tmp_path, [S(1)])
        store.write("scans_" + s.subnet_id, ["khong", "phai", "dict"])
        with pytest.raises(HistoryUnreadable):
            sc.run_scan(s.subnet_id)
        store.write("scans_" + s.subnet_id, {"scans": "x"})
        with pytest.raises(HistoryUnreadable):
            sc.run_scan(s.subnet_id)

    def test_ghi_that_bai_khong_lam_hong_lich_su_cu(self, tmp_path, monkeypatch):
        store, _, s, sc = scripted(tmp_path, [S(1), S(2)])
        sc.run_scan(s.subnet_id)
        path = tmp_path / ("scans_%s.json" % s.subnet_id)
        before = path.read_bytes()
        monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(Exception):
            sc.run_scan(s.subnet_id)
        monkeypatch.undo()
        assert path.read_bytes() == before
        assert json.loads(before)["scans"][0]["started_at"].startswith("2026-12-01")

    def test_khoi_phuc_tu_ban_sao_luu_sau_khi_tep_hong(self, tmp_path):
        store, _, s, sc = scripted(tmp_path, [S(1), S(2), S(3)])
        sc.run_scan(s.subnet_id)
        sc.run_scan(s.subnet_id)
        name = "scans_" + s.subnet_id
        (tmp_path / (name + ".json")).write_text("hong", encoding="utf-8")
        store.restore_latest_backup(name)
        assert len(store.read(name)["scans"]) == 1
        sc.run_scan(s.subnet_id)       # quet tiep duoc sau khi khoi phuc

    def test_adapter_nem_loi_la_khong_ghi(self, tmp_path):
        class Boom(ProbeAdapter):
            name = "boom"
            requires_network = False

            def scan(self, subnet, ips, params):
                raise ValueError("chi tiet noi bo")
        store, _, s, sc = make_env(tmp_path, Boom())
        with pytest.raises(DiscoveryError):
            sc.run_scan(s.subnet_id)
        assert store.read("scans_" + s.subnet_id) is None

    def _adapter_tra(self, tmp_path, mut):
        class A(ProbeAdapter):
            name = "a"
            requires_network = False

            def scan(self, subnet, ips, params):
                si = ScanInput(cidr=subnet.cidr, started_at=datetime(2026, 12, 1, 8, tzinfo=TZ),
                               finished_at=datetime(2026, 12, 1, 8, 1, tzinfo=TZ), adapter_name="a", requires_network=False,
                               arp_available=True, complete=True, observations=[])
                return mut(si)
        return make_env(tmp_path, A())

    def test_thoi_gian_khong_mui_gio_bi_tu_choi(self, tmp_path):
        def mut(si):
            si.started_at = datetime(2026, 12, 1, 8)
            return si
        store, _, s, sc = self._adapter_tra(tmp_path, mut)
        with pytest.raises(DiscoveryError):
            sc.run_scan(s.subnet_id)
        assert store.read("scans_" + s.subnet_id) is None

    def test_cidr_tra_ve_khac_bi_tu_choi(self, tmp_path):
        def mut(si):
            si.cidr = "10.98.0.0/24"
            return si
        _, _, s, sc = self._adapter_tra(tmp_path, mut)
        with pytest.raises(DiscoveryError):
            sc.run_scan(s.subnet_id)

    def test_thoi_gian_khong_tang_so_voi_lan_truoc_bi_tu_choi(self, tmp_path):
        store, _, s, sc = scripted(tmp_path, [S(2), S(1)])
        sc.run_scan(s.subnet_id)
        with pytest.raises(DiscoveryError):
            sc.run_scan(s.subnet_id)
        assert len(store.read("scans_" + s.subnet_id)["scans"]) == 1

    def test_vuot_max_hosts_trong_scanner(self, tmp_path):
        a = FixtureAdapter({"10.99.0.0/24": [S(1)]})
        _, _, s, sc = make_env(tmp_path, a, params=DiscoveryParams(max_hosts_per_subnet=100))
        with pytest.raises(DiscoveryError):
            sc.run_scan(s.subnet_id)
        assert a.calls == []

    def test_khong_ghi_truong_nhay_cam_va_log_khong_lo(self, tmp_path):
        _, _, s, sc = scripted(tmp_path, [S(1)])
        sc.run_scan(s.subnet_id)
        text = (tmp_path / ("scans_%s.json" % s.subnet_id)).read_text(encoding="utf-8").lower()
        for w in ("password", "secret", "community", "token"):
            assert w not in text
