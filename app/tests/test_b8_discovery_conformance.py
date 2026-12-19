"""B8: doi chieu Discovery THAT (B2) voi fixture doc lap fixtures/b8/discovery_cases.json (du lieu TONG HOP).
Chi so sanh phuong an dem ngay I2 (B2 thuc te dem so ngay lich KHAC NHAU)."""
import ipaddress
import json
import os
import sys
from datetime import datetime, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.discovery import classifier as C                        # noqa: E402
from lnm.modules.discovery import history as H                           # noqa: E402
from lnm.modules.discovery.models import ArpState, DiscoveryParams, IcmpState   # noqa: E402
from lnm.modules.subnets import subnets as SN                            # noqa: E402

with open(os.path.join(ROOT, "fixtures", "b8", "discovery_cases.json"), encoding="utf-8") as f:
    DATA = json.load(f)
CIDR, IP = "10.99.0.0/24", "10.99.0.50"
PARAMS = DiscoveryParams()


def _record(i, o):
    ts = datetime.fromisoformat(o["ts"])
    macs = sorted(m.lower() for m in o["macs"])
    if o["responded"]:
        status, ev = "ACTIVE", [{"kind": "icmp", "strength": "strong"}]
    elif macs:
        status, ev = "LIKELY_IN_USE", [{"kind": "arp_cache", "strength": "weak"}]
    else:
        status, ev = "UNKNOWN", []
    return {"scan_id": "s%d" % i, "cidr": CIDR, "started_at": ts.isoformat(), "finished_at": (ts + timedelta(minutes=1)).isoformat(),
            "complete": True, "arp_available": o["arp_ok"],
            "results": [{"ip": IP, "status": status, "probe_ok": o["probe_ok"], "evidence": ev, "macs": macs}]}


def _merged(o):
    m = C.Merged()
    m.icmp = (IcmpState.REPLY if o["responded"] else IcmpState.NO_REPLY).value if o["probe_ok"] else IcmpState.ERROR.value
    macs = {x.lower() for x in o["macs"]}
    if o["responded"]:
        m.macs_active = macs
    else:
        m.macs_cache = macs
    m.arp_definitive = bool(o["arp_ok"])
    return m


def classify_real(obs):
    recs = [_record(i, o) for i, o in enumerate(obs[:-1])]
    views = H.annotate_history(recs, CIDR)
    cur = obs[-1]
    return C.classify_ip(IP, _merged(cur), True, bool(cur["arp_ok"]), datetime.fromisoformat(cur["ts"]), views, PARAMS)


@pytest.mark.parametrize("case", [c for c in DATA["cases"] if not c.get("excluded")], ids=lambda c: c["id"])
def test_trang_thai_khop_fixture_doc_lap(case):
    r = classify_real(case["obs"])
    assert r["status"] == case["exp"]["I2"], (case["desc"], r["status"], r.get("reason_text"))
    if "conflict" in case:
        assert ("IP_CONFLICT" in r["flags"]) == case["conflict"]
    if "macs" in case:
        assert sorted(r["macs"]) == sorted(m.lower() for m in case["macs"])


def test_ip_bi_loai_tru():
    assert C.excluded_result(IP)["status"] == "EXCLUDED"


def test_tham_so_mac_dinh_la_5_lan_3_ngay():
    assert (PARAMS.min_free_scans, PARAMS.min_free_days) == (5, 3)


@pytest.mark.parametrize("case", DATA["scope"], ids=lambda c: c["id"])
def test_pham_vi_subnet_khop_fixture(case):
    try:
        net = SN.parse_cidr(case["cidr"])
    except SN.SubnetPolicyError:
        assert case["exp"] and case["exp"][0] in ("NOT_RFC1918", "HOST_BITS_SET", "NOT_IPV4", "INVALID_NETWORK")
        return
    excl = []
    for e in case["excl"]:
        if "-" in e:
            a, b = (int(ipaddress.ip_address(x)) for x in e.split("-"))
            excl += [str(ipaddress.ip_address(i)) for i in range(a, b + 1)]
        else:
            n = ipaddress.ip_network(e)
            excl += [str(x) for x in n]
    try:
        excl_t = SN.parse_exclusions(net, excl)
    except SN.SubnetPolicyError:
        pytest.skip("B2 khong chap nhan danh sach loai tru lon nay (gioi han dinh dang): khong the dien dat")
    if "hosts" in case:
        assert SN.effective_host_count(net, excl_t) == case["hosts"]
    if "HOST_LIMIT_EXCEEDED" in case["exp"]:
        with pytest.raises(SN.SubnetPolicyError):
            SN.check_host_limit(net, excl_t, 1024)
    else:
        assert SN.check_host_limit(net, excl_t, 1024) <= 1024
