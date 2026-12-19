"""Kiem thu B2: ban ghi lich su hong khong bao gio dong gop bang chung."""
import copy
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.discovery import classifier as K       # noqa: E402
from lnm.modules.discovery import history as H          # noqa: E402
from lnm.modules.discovery.models import (ArpState, DiscoveryParams, IcmpState, Observation)   # noqa: E402

TZ = timezone(timedelta(hours=7))
CIDR = "10.99.0.0/24"
IP = "10.99.0.50"
OTHER = "10.99.0.51"
P = DiscoveryParams()


def good(i, ip=IP, ev=True, **over):
    t = datetime(2026, 12, 1, 8, 0, tzinfo=TZ) + timedelta(days=i)
    r = {"ip": ip, "status": "ACTIVE" if ev else "UNKNOWN", "probe_ok": True, "macs": ["02:00:00:00:00:01"] if ev else [],
         "evidence": [{"kind": "icmp", "strength": "strong"}] if ev else []}
    rec = {"scan_id": "s%d" % i, "cidr": CIDR, "started_at": t.isoformat(), "finished_at": (t + timedelta(minutes=1)).isoformat(),
           "complete": True, "arp_available": True, "results": [r]}
    rec.update(over)
    return rec


def state(records, ip=IP):
    v = H.annotate_history(records, CIDR)
    return [H.record_state(x, ip) for x in v]


def cls_now(records, day=1, ip=IP):
    """Phan loai IP khong co quan sat dang tin (NO_REPLY/NONE) o lan quet hien tai sau cac ban ghi."""
    v = H.annotate_history(records, CIDR)
    m = K.merge([Observation(ip=ip, icmp=IcmpState.NO_REPLY, arp=ArpState.NO_ENTRY)])
    return K.classify_ip(ip, m, True, True, datetime(2026, 12, 1, 8, 0, tzinfo=TZ) + timedelta(days=day), v, P)


class TestRecordStructure:
    def test_ban_ghi_tot_cho_bang_chung(self):
        assert state([good(0)]) == [H.EVIDENCE]
        assert cls_now([good(0)])["reason"] == "seen_recently"

    def _mut(self, fn):
        r = good(0)
        fn(r)
        return r

    @pytest.mark.parametrize("name,fn", [
        ("cidr khac", lambda r: r.update(cidr="10.98.0.0/24")),
        ("thieu cidr", lambda r: r.pop("cidr")),
        ("thoi gian khong mui gio", lambda r: r.update(started_at="2026-12-01T08:00:00")),
        ("thoi gian la so", lambda r: r.update(started_at=12345)),
        ("thoi gian rac", lambda r: r.update(started_at="hom qua")),
        ("finished som hon started", lambda r: r.update(finished_at="2026-11-01T00:00:00+07:00")),
        ("complete khong phai bool", lambda r: r.update(complete="true")),
        ("arp_available khong phai bool", lambda r: r.update(arp_available=1)),
        ("thieu results", lambda r: r.pop("results")),
        ("results khong phai list", lambda r: r.update(results={"a": 1})),
        ("thieu scan_id", lambda r: r.pop("scan_id")),
        ("scan_id rong", lambda r: r.update(scan_id="")),
    ])
    def test_hong_cau_truc_ban_ghi_khong_dong_gop_bang_chung(self, name, fn):
        recs = [self._mut(fn)]
        assert state(recs) == [H.INVALID_STRUCT], name
        assert cls_now(recs)["status"] != "LIKELY_IN_USE", name
        assert cls_now(recs)["evidence"] == []

    def test_ban_ghi_khong_phai_dict(self):
        for bad in (None, 5, "x", [1]):
            assert state([bad]) == [H.INVALID_STRUCT]

    def test_scan_id_trung_ban_ghi_sau_bi_loai(self):
        a, b = good(0), good(1)
        b["scan_id"] = a["scan_id"]
        assert state([a, b]) == [H.EVIDENCE, H.INVALID_STRUCT]

    def test_thoi_gian_khong_tang_dan_ban_ghi_sai_bi_loai(self):
        assert state([good(2), good(1), good(3)]) == [H.EVIDENCE, H.INVALID_STRUCT, H.EVIDENCE]


class TestResultLevel:
    def _one(self, **change):
        r = good(0)
        r["results"][0].update(change)
        return r

    @pytest.mark.parametrize("change", [
        {"ip": "10.99.1.50"},              # ngoai subnet
        {"ip": "10.99.0.0"},               # dia chi mang
        {"ip": "10.99.0.255"},             # broadcast
        {"ip": "10.99.0.050"},             # so 0 dan dau
        {"ip": "abc"}, {"ip": None}, {"ip": "::1"},
        {"status": "CERTAIN_FREE"}, {"status": None},
        {"probe_ok": "yes"},
        {"evidence": "icmp"}, {"evidence": [{"kind": "icmp"}]},
        {"evidence": [{"kind": "icmp", "strength": "weak"}]},          # sai do manh
        {"evidence": [{"kind": "arp_cache", "strength": "strong"}]},   # sai do manh
        {"evidence": [{"kind": "magic", "strength": "strong"}]},
        {"evidence": [], "status": "ACTIVE"},                          # ACTIVE ma khong co bang chung
        {"macs": "02:00:00:00:00:01"}, {"macs": ["XX"]}, {"macs": ["02-00-00-00-00-01"]},
    ])
    def test_ket_qua_hong_khong_dong_gop_bang_chung_cho_ip_do(self, change):
        recs = [self._one(**change)]
        assert cls_now(recs)["status"] != "LIKELY_IN_USE", change
        assert state(recs) == [H.INVALID_STRUCT]

    def test_possibly_free_hoac_excluded_kem_bang_chung_la_hong(self):
        for st in ("POSSIBLY_FREE", "EXCLUDED"):
            assert state([self._one(status=st)]) == [H.INVALID_STRUCT]

    def test_ket_qua_ip_trung_trong_mot_ban_ghi_bi_loai_ca_hai(self):
        r = good(0)
        r["results"].append(copy.deepcopy(r["results"][0]))
        assert state([r]) == [H.INVALID_STRUCT]

    def test_bang_chung_khong_gan_sang_ip_khac(self):
        r = good(0, ip=IP)
        # bang chung cua IP .50 khong lam .51 thanh LIKELY_IN_USE
        assert state([r], ip=OTHER) == [H.INVALID_STRUCT]
        assert cls_now([r], ip=OTHER)["status"] != "LIKELY_IN_USE"

    def test_ket_qua_hong_cua_ip_khac_khong_anh_huong_ip_tot(self):
        r = good(0)
        r["results"].append({"ip": "garbage", "status": 5})
        assert state([r]) == [H.EVIDENCE]

    def test_bang_chung_gia_trong_ban_ghi_hong_khong_lam_ip_thanh_in_use(self):
        r = good(0, cidr="10.77.0.0/24")                      # bang chung hop le nhung ban ghi thuoc subnet khac
        assert cls_now([r])["status"] != "LIKELY_IN_USE"

    def test_ban_ghi_hong_khong_the_gop_vao_chuoi_possibly_free(self):
        # 4 ban ghi tot khong bang chung + 1 ban ghi hong chen giua => chuoi bi cat, khong du lich su
        recs = [good(i, ev=False) for i in range(4)]
        recs[1] = good(1, ev=False, complete="yes")
        out = cls_now(recs, day=4)
        assert out["status"] == "UNKNOWN" and out["free_chain"]["scans"] == 3

    def test_ban_ghi_thieu_ip_cat_chuoi(self):
        recs = [good(i, ev=False) for i in range(4)]
        recs[2]["results"] = []
        out = cls_now(recs, day=4)
        assert out["free_chain"]["scans"] == 2 and out["status"] == "UNKNOWN"


class TestObservationInvalid:
    def test_quan_sat_khong_hop_le_van_giu_bang_chung_nhung_cat_chuoi(self):
        a = good(0, ev=True)
        a["results"][0]["probe_ok"] = False
        assert state([a]) == [H.EVIDENCE]
        b = good(0, ev=False)
        b["results"][0]["probe_ok"] = False
        assert state([b]) == [H.INVALID_OBS]
        c = good(0, ev=False, complete=False)
        assert state([c]) == [H.INVALID_OBS]
        d = good(0, ev=False, arp_available=False)
        assert state([d]) == [H.INVALID_OBS]

    def test_khong_ghi_bang_chung_tu_nhung_gi_chi_la_tung_thay(self):
        # seen_recently khong tao bang chung moi => khong keo dai vo han
        recs = [good(0)]
        seen = cls_now(recs, day=1)
        assert seen["status"] == "LIKELY_IN_USE" and seen["evidence"] == []
        # luu ban ghi "seen_recently" nhu he thong se luu: status LIKELY nhung khong co evidence
        r = good(1, ev=False)
        r["results"][0]["status"] = "LIKELY_IN_USE"
        recs.append(r)
        recs += [good(i, ev=False) for i in range(2, 6)]
        assert cls_now(recs, day=6)["status"] != "LIKELY_IN_USE"


class TestHelpers:
    def test_last_known_macs_bo_qua_ban_ghi_hong(self):
        a = good(0)
        b = good(1)
        b["cidr"] = "10.1.0.0/24"
        b["results"][0]["macs"] = ["02:00:00:00:00:99"]
        v = H.annotate_history([a, b], CIDR)
        assert H.last_known_macs(v, IP) == {"02:00:00:00:00:01"}

    def test_recent_evidence_cua_so(self):
        recs = [good(0)] + [good(i, ev=False) for i in range(1, 5)]
        v = H.annotate_history(recs, CIDR)
        assert H.recent_evidence(v, IP, 5) is False      # cua so = 4 ban ghi cuoi, bang chung o ban ghi dau => ngoai cua so
        assert H.recent_evidence(v[:4], IP, 5) is True
        assert H.recent_evidence(v, IP, 1) is False

    def test_annotate_khong_nem_loi_voi_rac(self):
        assert [x.ok for x in H.annotate_history([None, 1, "x", {}, []], CIDR)] == [False] * 5
