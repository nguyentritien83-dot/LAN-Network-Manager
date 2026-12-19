"""B8.1: Bang thong (Traffic Usage) - Demo/Fixture. Gia tri mong doi tinh TAY (khong lay tu chinh ham dang test)."""
import http.client
import json
import os
import shutil
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.bandwidth import rates as R                             # noqa: E402
from lnm.modules.bandwidth import service as S                           # noqa: E402
from lnm.modules.bandwidth.source import FixtureCounterSource, NotAvailable, SnmpCounterSource   # noqa: E402
from lnm_ui.app_core import AppController                                # noqa: E402
from lnm_ui.server import LnmServer                                      # noqa: E402

P = R.BandwidthParams()
FX = os.path.join(ROOT, "fixtures", "bandwidth_10_99_0_0_24.json")


def cnt(i, o, bits=64, speed=1000, up="up"):
    return {"in_octets": i, "out_octets": o, "counter_bits": bits, "speed_mbps": speed, "oper_status": up}


# ---------------------------------------------------------------- tinh toc do
def test_toc_do_binh_thuong_64bit():
    r = R.port_rate(cnt(0, 0), cnt(375_000_000, 37_500_000), 30, P)          # 375 MB / 30 s = 100 Mbps ; 37.5 MB / 30 s = 10 Mbps
    assert r["in_bps"] == 100_000_000 and r["out_bps"] == 10_000_000 and r["status"] == "OK"
    assert r["in_util_pct"] == 10.0 and r["out_util_pct"] == 1.0 and r["wrapped"] is False


def test_tran_bo_dem_32bit_mot_lan():
    prev = cnt(4_294_000_000, 0, bits=32, speed=100)
    cur = cnt(29_032_704, 3_750_000, bits=32, speed=100)                      # tang that 30,000,000 B -> 8 Mbps sau 30 s
    r = R.port_rate(prev, cur, 30, P)
    assert r["in_bps"] == 8_000_000 and r["wrapped"] is True and r["in_util_pct"] == 8.0 and r["status"] == "OK"


def test_tran_32bit_khong_ro_toc_do_khong_kiem_chung_duoc():
    r = R.port_rate(cnt(4_294_000_000, 0, 32, None), cnt(29_032_704, 0, 32, None), 30, P)
    assert r["in_bps"] is None and r["in_reason"] == "SPEED_UNKNOWN_CANNOT_VALIDATE_WRAP"


def test_bo_dem_64bit_giam_la_reset_khong_bia_so():
    r = R.port_rate(cnt(900_000_000_000, 10), cnt(1_000_000, 10 + 37_500_000), 30, P)
    assert r["in_bps"] is None and r["in_reason"] == "COUNTER_RESET"
    assert r["out_bps"] == 10_000_000 and r["status"] == "PARTIAL"


def test_giam_32bit_nhung_toc_do_vo_ly_bi_loai():
    r = R.port_rate(cnt(3_000_000_000, 0, 32, 1000), cnt(10, 0, 32, 1000), 5, P)   # neu coi la tran: ~2.07 Gbps > 1 Gbps
    assert r["in_bps"] is None and r["in_reason"] == "RATE_EXCEEDS_LINK_SPEED"


def test_toc_do_vuot_toc_do_lien_ket_bi_loai_ca_khi_khong_tran():
    r = R.port_rate(cnt(0, 0, 64, 100), cnt(3_750_000_000, 0, 64, 100), 30, P)      # 1 Gbps tren cong 100 Mbps
    assert r["in_bps"] is None and r["in_reason"] == "RATE_EXCEEDS_LINK_SPEED"


@pytest.mark.parametrize("interval,reason", [(0, "NON_POSITIVE_INTERVAL"), (-5, "NON_POSITIVE_INTERVAL"), (4.9, "INTERVAL_TOO_SHORT"), (901, "INTERVAL_TOO_LONG")])
def test_khoang_thoi_gian_khong_hop_le(interval, reason):
    r = R.port_rate(cnt(0, 0), cnt(1000, 1000), interval, P)
    assert r["status"] == "INVALID" and r["in_reason"] == reason and r["in_bps"] is None


def test_do_rong_bo_dem_doi_hoac_sai():
    assert R.port_rate(cnt(0, 0, 32), cnt(1, 1, 64), 30, P)["in_reason"] == "COUNTER_WIDTH_INVALID_OR_CHANGED"
    assert R.port_rate(cnt(0, 0, 16), cnt(1, 1, 16), 30, P)["in_reason"] == "COUNTER_WIDTH_INVALID_OR_CHANGED"


@pytest.mark.parametrize("bad", [None, "5", -1, 1.5, True])
def test_gia_tri_bo_dem_khong_hop_le(bad):
    r = R.port_rate(cnt(bad, 0), cnt(100, 100), 30, P)
    assert r["in_bps"] is None and r["in_reason"] == "COUNTER_INVALID"


def test_cong_khong_len_va_toc_do_khong_ro():
    r = R.port_rate(cnt(0, 0, up="down"), cnt(1000, 1000, up="down"), 30, P)
    assert r["status"] == "PORT_NOT_UP"
    r = R.port_rate(cnt(0, 0, speed=None), cnt(3750, 3750, speed=None), 30, P)
    assert r["in_bps"] == 1000 and r["in_util_pct"] is None and r["status"] == "OK"


# ---------------------------------------------------------------- bao cao tu fixture
def doc():
    with open(FX, encoding="utf-8") as f:
        return json.load(f)


def by_name(rep):
    return {(s["switch_id"], p["name"]): p for s in rep["switches"] for p in s["ports"]}


def test_bao_cao_cong_tu_fixture_dung_gia_tri_tinh_tay():
    rep = S.build_port_rates(doc())
    pr = by_name(rep)
    g1 = pr[("sw-mau-1", "Gi1/0/1")]
    assert (g1["in_bps"], g1["out_bps"], g1["in_util_pct"], g1["out_util_pct"], g1["status"]) == (100e6, 10e6, 10.0, 1.0, "OK")
    f2 = pr[("sw-mau-1", "Fa1/0/2")]
    assert (f2["in_bps"], f2["out_bps"], f2["wrapped"], f2["in_util_pct"]) == (8e6, 1e6, True, 8.0)
    g3 = pr[("sw-mau-1", "Gi1/0/3")]
    assert (g3["in_bps"], g3["out_bps"]) == (2e6, 1e6)
    up = pr[("sw-mau-1", "Gi1/0/24")]
    assert (up["in_bps"], up["out_bps"], up["in_util_pct"], up["out_util_pct"]) == (480e6, 200e6, 48.0, 20.0)
    te = pr[("sw-mau-2", "Te1/0/5")]
    assert te["status"] == "PARTIAL" and te["in_reason"] == "COUNTER_RESET" and te["out_bps"] == 10e6 and te["out_util_pct"] == 0.4
    assert all(p["interval_s"] == 30 for p in pr.values())


def test_mot_mau_duy_nhat_la_no_baseline_khong_co_so_lieu():
    d = doc()
    d["samples"] = d["samples"][:1]
    rep = S.build_port_rates(d)
    assert {s["status"] for s in rep["switches"]} == {"NO_BASELINE"} and all(not s["ports"] for s in rep["switches"])


def test_switch_khong_doc_duoc_o_mau_moi_nhat_khong_dung_so_cu():
    d = doc()
    for sw in d["samples"][1]["switches"]:
        if sw["switch_id"] == "sw-mau-1":
            sw["ok"] = False
    rep = S.build_port_rates(d)
    s1 = [s for s in rep["switches"] if s["switch_id"] == "sw-mau-1"][0]
    assert s1["status"] == "SWITCH_DATA_NOT_READ" and s1["ports"] == []


def test_mau_khong_theo_thu_tu_va_thoi_gian_khong_mui_gio():
    d = doc()
    d["samples"].reverse()
    assert by_name(S.build_port_rates(d))[("sw-mau-1", "Gi1/0/1")]["in_bps"] == 100e6
    d = doc()
    d["samples"][0]["observed_at"] = "2026-12-12T13:40:00"
    rep = S.build_port_rates(d)
    assert rep["problems"] and all(s["status"] == "NO_BASELINE" for s in rep["switches"])


def test_cong_moi_khong_co_trong_mau_truoc():
    d = doc()
    d["samples"][1]["switches"][0]["ports"].append({"ifindex": 99, "name": "Gi1/0/99", "oper_status": "up", "speed_mbps": 1000, "counter_bits": 64, "in_octets": 5, "out_octets": 5})
    p = by_name(S.build_port_rates(d))[("sw-mau-1", "Gi1/0/99")]
    assert p["status"] == "NO_BASELINE_FOR_PORT" and p["in_bps"] is None


# ---------------------------------------------------------------- gan thiet bi
def ls(ip, sw, ifx, name, speed, reason=None, mac="02:00:00:00:00:01"):
    return {"ip": ip, "mac": mac, "hostnames": [], "switch_id": sw, "switch_name": sw.upper() if sw else None, "port_ifindex": ifx, "port_name": name,
            "speed_mbps": speed, "unknown_reason": reason}


def test_chi_gan_so_lieu_khi_link_speed_da_gan_thiet_bi_cho_cong():
    rep = S.build_port_rates(doc())
    rows = S.build_device_rows([
        ls("10.99.0.10", "sw-mau-1", 1, "Gi1/0/1", 1000),
        ls("10.99.0.11", "sw-mau-1", 3, "Gi1/0/3", None, "PORT_MULTI_MAC"),
        ls("10.99.0.12", None, None, None, None, "SWITCH_NOT_FOUND"),
        ls("10.99.0.13", "sw-mau-2", 5, "Te1/0/5", 2500),
        ls("10.99.0.14", "sw-khong-co", 1, "X", 1000)], rep)
    r = {x["ip"]: x for x in rows}
    assert (r["10.99.0.10"]["upload_bps"], r["10.99.0.10"]["download_bps"], r["10.99.0.10"]["status"]) == (100e6, 10e6, "OK")
    assert r["10.99.0.11"]["status"] == "NOT_ATTRIBUTED" and r["10.99.0.11"]["reason"] == "PORT_MULTI_MAC" and r["10.99.0.11"]["upload_bps"] is None
    assert r["10.99.0.12"]["status"] == "NOT_ATTRIBUTED"
    assert r["10.99.0.13"]["status"] == "PARTIAL" and r["10.99.0.13"]["upload_bps"] is None and r["10.99.0.13"]["download_bps"] == 10e6
    assert r["10.99.0.14"]["status"] == "NO_DATA"
    assert rows[0]["ip"] == "10.99.0.10"                                   # sap theo tong luu luong giam dan


# ---------------------------------------------------------------- nguon
def test_nguon_that_chua_trien_khai_va_fixture_hop_le():
    with pytest.raises(NotAvailable):
        SnmpCounterSource("192.0.2.1")
    assert FixtureCounterSource.from_file(FX).doc["samples"]
    with pytest.raises(ValueError):
        FixtureCounterSource({"nope": 1})


def test_module_khong_nhap_thu_vien_mang():
    import ast
    base = os.path.join(ROOT, "lnm", "modules", "bandwidth")
    for fn in os.listdir(base):
        if fn.endswith(".py"):
            with open(os.path.join(base, fn), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            imps = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            imps |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
            assert not (imps & {"socket", "subprocess", "requests", "urllib", "http", "pysnmp", "os", "ctypes"}), (fn, imps)


# ---------------------------------------------------------------- API (chay pipeline Demo that)
class Api:
    def __init__(self, ctl):
        self.ctl, self.srv = ctl, LnmServer(ctl, 0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.port, timeout=30)
        h, data = {}, None
        if body is not None:
            data = json.dumps(body); h["Content-Type"] = "application/json"
        h["X-LNM-Token"] = self.srv.token
        c.request(method, path, data, h)
        r = c.getresponse()
        out = json.loads(r.read().decode("utf-8") or "{}")
        c.close()
        return r.status, out

    def close(self):
        self.srv.shutdown(); self.srv.server_close(); self.ctl.close()


def test_api_bang_thong_sau_khi_chay_pipeline(tmp_path):
    fx = tmp_path / "fx"
    shutil.copytree(os.path.join(ROOT, "fixtures"), fx)
    api = Api(AppController(str(tmp_path / "d"), fixture_dir=str(fx)))
    try:
        assert api.call("POST", "/api/profile", {"profile": "multi"})[0] == 200
        ids = [s["subnet_id"] for s in api.call("GET", "/api/subnets")[1]["subnets"]]
        assert api.call("POST", "/api/run", {"subnet_ids": ids})[0] == 202
        api.ctl.wait(60)
        st, d = api.call("GET", "/api/bandwidth?subnet=" + ids[0])
        assert st == 200 and d["available"] is True and d["source"]["kind"] == "FIXTURE"
        ports = {(p["switch_id"], p["ifindex"]): p for p in d["ports"]}
        assert len(ports) == 5 and d["summary"]["ports"] == 5
        for r in d["devices"]:                                              # nhat quan: so lieu thiet bi == so lieu cong da gan
            if r["upload_bps"] is not None or r["download_bps"] is not None:
                assert r["port"] and r["switch"] and r["link_mbps"] is not None
            else:
                assert r["reason"] or r["status"] in ("NO_DATA", "NOT_ATTRIBUTED")
        assert [p for p in d["ports"] if p["status"] == "PARTIAL"][0]["in_reason"] == "COUNTER_RESET"
        assert d["summary"]["devices_with_data"] == len([r for r in d["devices"] if r["upload_bps"] is not None or r["download_bps"] is not None])
        assert "Link Speed" in d["note"] and "KHÔNG" in d["source"]["text"]
        # khong co nguon -> NOT AVAILABLE (khong bia so)
        api.ctl._bw_doc = None
        assert api.call("GET", "/api/bandwidth?subnet=" + ids[0])[1]["available"] is False
    finally:
        api.close()
