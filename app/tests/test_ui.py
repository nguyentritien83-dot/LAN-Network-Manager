"""B6 - kiem thu giao dien (Demo/Fixture): may chu cuc bo, tich hop B4, hien thi, bao cao, loi, bao mat."""
import copy
import csv
import io
import json
import os
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.reports import discovery_report as DR                    # noqa: E402
from lnm_ui import app_core as AC                                         # noqa: E402
from lnm_ui import views as V                                             # noqa: E402
from lnm_ui.app_core import AppController                                 # noqa: E402
from lnm_ui.server import LnmServer                                       # noqa: E402

FIX = os.path.join(ROOT, "fixtures")


def _strip_b7_socket_exception(t):
    """Chi bo ba dong da duoc ghi nhan (import + dat tuy chon cong rieng tren Windows); moi cach dung socket khac van bi chan boi test."""
    allowed = ("import socket", 'if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):',
               "self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)")
    out = []
    for line in t.split("\n"):
        if line.strip() in allowed:
            continue
        out.append(line)
    return "\n".join(out)


class Client:
    def __init__(self, ctl):
        self.ctl = ctl
        self.srv = LnmServer(ctl, 0)
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()
        self.base = "http://127.0.0.1:%d" % self.srv.port
        self.token = self.srv.token

    def req(self, path, body=None, token=True, host=None, raw=None, headers=None):
        h = dict(headers or {})
        data = None
        if body is not None or raw is not None:
            data = raw if raw is not None else json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
            if token:
                h["X-LNM-Token"] = self.token
        if host:
            h["Host"] = host
        r = urllib.request.Request(self.base + path, data=data, headers=h)
        try:
            with urllib.request.urlopen(r, timeout=20) as resp:
                b = resp.read()
                return resp.status, b, dict(resp.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def get(self, path, **k):
        st, b, h = self.req(path, **k)
        return st, (json.loads(b.decode("utf-8")) if h.get("Content-Type", "").startswith("application/json") else b)

    def post(self, path, body, **k):
        st, b, h = self.req(path, body=body, **k)
        return st, json.loads(b.decode("utf-8"))

    def run(self, ids, wait=True):
        st, j = self.post("/api/run", {"subnet_ids": ids})
        assert st == 202, j
        if wait:
            self.ctl.wait(60)
        return self.get("/api/job")[1]["job"]

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.ctl.close()


def mkctl(tmp, fixture_dir=None, now_fn=None):
    return AppController(str(tmp / "d"), fixture_dir=fixture_dir, now_fn=now_fn)


@pytest.fixture
def cl(tmp_path):
    c = Client(mkctl(tmp_path))
    yield c
    c.close()


@pytest.fixture
def cl1(cl):
    st, j = cl.post("/api/profile", {"profile": "single"})
    assert st == 200
    return cl


@pytest.fixture
def cl2(cl):
    st, j = cl.post("/api/profile", {"profile": "multi"})
    assert st == 200
    return cl


def sids(cl):
    return [s["subnet_id"] for s in cl.get("/api/subnets")[1]["subnets"]]


# =========================================================== khoi dong / che do
class TestStartup:
    def test_khoi_dong_che_do_demo_va_operational_khong_kha_dung(self, cl):
        st, s = cl.get("/api/state")
        assert st == 200 and s["mode"] == "DEMO_FIXTURE" and s["allow_network"] is False and s["read_only"] is True
        assert s["modes"]["OPERATIONAL"]["available"] is False and s["modes"]["OPERATIONAL"]["status"] == "NOT AVAILABLE"
        assert s["language_default"] == "vi" and "NOT TESTED" in s["windows_status"]
        for k in ("store_dir", "log_dir", "reports_dir"):
            assert os.path.isdir(s[k])

    def test_chi_lang_nghe_loopback(self, cl):
        assert cl.srv.server_address[0] == "127.0.0.1"

    def test_trang_chinh_va_tai_nguyen_tinh(self, cl):
        st, b = cl.get("/")
        assert st == 200 and b"LAN Network Manager" in b and b"__LNM_TOKEN__" not in b and cl.token.encode() in b
        assert cl.get("/app.js")[0] == 200 and cl.get("/style.css")[0] == 200
        assert cl.get("/lnm_ui/app_core.py")[0] == 404 and cl.get("/../config.example.json")[0] == 404

    def test_tieu_de_bao_mat(self, cl):
        _, _, h = cl.req("/")
        assert "default-src 'self'" in h["Content-Security-Policy"] and h["X-Frame-Options"] == "DENY" and h["Cache-Control"] == "no-store"

    def test_chua_chon_fixture_thi_khong_co_du_lieu_va_khong_bia(self, cl):
        assert cl.get("/api/subnets")[1]["subnets"] == []
        st, d = cl.get("/api/dashboard")
        assert d["subnets"] == [] and d["multi"] is None and sum(d["totals"].values()) == 0
        assert cl.get("/api/alerts")[1]["alerts"] == []

    def test_chon_fixture_va_chon_sai(self, cl):
        assert cl.post("/api/profile", {"profile": "xyz"})[0] == 400
        st, j = cl.post("/api/profile", {"profile": "multi"})
        assert st == 200 and [s["cidr"] for s in j["subnets"]] == ["10.99.0.0/24", "10.99.1.0/24"]
        st, j = cl.post("/api/profile", {"profile": "multi"})                 # chon lai khong nhan doi
        assert len(j["subnets"]) == 2

    def test_snapshot_chua_co_hien_NOT_AVAILABLE(self, cl1):
        s = sids(cl1)[0]
        for ep in ("discovery", "linkspeed", "topology"):
            st, d = cl1.get("/api/%s?subnet=%s" % (ep, s))
            assert st == 200 and d["available"] is False and d["status"] == "NOT AVAILABLE"
        assert cl1.get("/api/discovery?subnet=khong-co")[0] == 404
        assert cl1.get("/api/discovery")[0] == 400


# =========================================================== bao mat may chu
class TestSecurity:
    def test_post_thieu_token_bi_tu_choi(self, cl):
        assert cl.post("/api/profile", {"profile": "single"}, token=False)[0] == 403
        assert cl.get("/api/subnets")[1]["subnets"] == []

    def test_token_sai(self, cl):
        st, b, _ = cl.req("/api/profile", body={"profile": "single"}, token=False, headers={"X-LNM-Token": "sai"})
        assert st == 403

    def test_host_la_bi_tu_choi_chong_dns_rebinding(self, cl):
        assert cl.req("/api/state", host="evil.example.com")[0] == 403
        assert cl.req("/", host="evil.example.com")[0] == 403
        assert cl.req("/api/profile", body={"profile": "single"}, host="evil.example.com")[0] == 403

    def test_body_qua_lon_va_json_hong(self, cl):
        st, b, _ = cl.req("/api/profile", raw=b"x" * (70 * 1024))
        assert st == 413
        assert cl.req("/api/profile", raw=b"{hong")[0] == 400
        assert cl.req("/api/profile", raw=b"[1,2]")[0] == 400

    def test_duong_dan_la(self, cl):
        assert cl.get("/api/khong-co")[0] == 404
        assert cl.req("/api/khong-co", body={})[0] == 404

    @pytest.mark.parametrize("p", ["../../etc/passwd", "..%2f..%2fconfig.example.json", "/etc/passwd", "a\\b", "", "export-x/../../x", "%00"])
    def test_tai_ve_chong_duyet_thu_muc(self, cl, p):
        st, _, _ = cl.req("/api/download?path=" + p)
        assert st in (400, 404)

    def test_khong_bind_moi_giao_dien(self):
        for dp, _, fs in os.walk(os.path.join(ROOT, "lnm_ui")):
            for f in fs:
                if f.endswith(".py"):
                    assert "0.0.0.0" not in open(os.path.join(dp, f), encoding="utf-8").read()

    def test_ma_nguon_ui_khong_co_thu_vien_mang_hay_he_thong(self):
        bad = ["urllib.request", "http.client", "import socket", "subprocess", "sqlite3", "ctypes", "winreg", "paramiko", "pysnmp", "requests", "ipc_v2", "os.system"]
        for dp, _, fs in os.walk(os.path.join(ROOT, "lnm_ui")):
            for f in fs:
                if f.endswith(".py") and f not in ("lanview.py", "speed.py", "pinger.py"):   # B7.8: ngoai le, rang buoc rieng o test_lanview.py; B8.2: pinger.py (ping thiet bi do nguoi dung chon), rang buoc rieng o test_b8_monitor.py
                    t = open(os.path.join(dp, f), encoding="utf-8").read()
                    if f == "server.py":      # B7: ngoai le hep, duy nhat: hang so socket de dat SO_EXCLUSIVEADDRUSE tren socket lang nghe (Windows)
                        t = _strip_b7_socket_exception(t)
                    for b in bad:
                        assert b not in t, (f, b)

    def test_js_khong_dung_innerHTML_voi_du_lieu(self):
        js = open(os.path.join(ROOT, "lnm_ui", "static", "app.js"), encoding="utf-8").read()
        assert "innerHTML" not in js and "outerHTML" not in js and "insertAdjacentHTML" not in js and "eval(" not in js and "document.write" not in js

    def test_chi_dung_fixture_adapter_va_khong_mo_mang(self, cl2):
        a = cl2.ctl._service._adapters
        assert all(not x.requires_network for x in a.values()) and cl2.ctl.config.allow_network is False
        ids = sids(cl2)
        cl2.run(ids)
        assert cl2.ctl._disc.calls and all(c["cidr"].startswith("10.99.") for c in cl2.ctl._disc.calls)


# =========================================================== chay quy trinh + tich hop B4
class TestRun:
    def test_chay_mot_subnet_thanh_cong_va_job_hoan_tat(self, cl1):
        j = cl1.run(sids(cl1))
        assert j["state"] == "SUCCESS" and j["kind"] == "single" and j["results"][0]["overall_status"] == "COMPLETE" and j["error"] is None
        st, d = cl1.get("/api/dashboard")
        c = d["subnets"][0]
        assert c["available"] and c["integrity"] == "OK" and c["modules"] == {"discovery": "SUCCESS", "linkspeed": "SUCCESS", "topology": "SUCCESS"}

    def test_khong_treo_giao_dien_khi_chay(self, cl1, monkeypatch):
        from lnm.modules.integration.orchestrator import IntegratedService
        real = IntegratedService.run
        gate = threading.Event()

        def slow(self, sid, now):
            gate.wait(10)
            return real(self, sid, now)
        monkeypatch.setattr(IntegratedService, "run", slow)
        ids = sids(cl1)
        st, j = cl1.post("/api/run", {"subnet_ids": ids})
        assert st == 202 and j["job"]["state"] == "RUNNING"
        t0 = time.time()
        assert cl1.get("/api/state")[0] == 200 and cl1.get("/api/job")[1]["job"]["state"] == "RUNNING"       # server van tra loi
        assert time.time() - t0 < 5
        assert cl1.post("/api/run", {"subnet_ids": ids})[0] == 409                    # khong chay song song
        assert cl1.post("/api/profile", {"profile": "multi"})[0] == 409
        assert cl1.post("/api/shutdown", {})[0] == 409                                # khong thoat khi dang chay
        gate.set()
        cl1.ctl.wait(60)
        assert cl1.get("/api/job")[1]["job"]["state"] == "SUCCESS"

    def test_dau_vao_sai(self, cl1):
        for bad in ([], "x", None, ["a", "a"], [1], ["khong-co"]):
            assert cl1.post("/api/run", {"subnet_ids": bad})[0] == 400

    def test_trang_thai_ip_dung_nhu_B2_khong_dien_giai_lai(self, cl1):
        s = sids(cl1)[0]
        for _ in range(4):
            assert cl1.run([s])["state"] in ("SUCCESS", "PARTIAL")
        st, d = cl1.get("/api/discovery?subnet=" + s)
        rows = DR.build_report(cl1.ctl.store, s)["rows"]
        assert [r["ip"] for r in d["rows"]] == [r["ip"] for r in rows]
        assert [r["status"] for r in d["rows"]] == [r["status"] for r in rows]
        assert [r["reason"] for r in d["rows"]] == [r["reason"] for r in rows]
        assert set(r["status"] for r in d["rows"]) <= set(V.IP_STATUSES) and sum(d["counts"].values()) == 254
        assert d["counts"]["ACTIVE"] >= 1 and d["source"]["scan_id"].startswith(s) and d["source"]["observed_at"]
        assert d["source"]["adapter"] == "fixture"

    def test_possibly_free_chi_hien_voi_chuoi_du_lich_su(self, cl1):
        s = sids(cl1)[0]
        for _ in range(7):
            cl1.run([s])
        d = cl1.get("/api/discovery?subnet=" + s)[1]
        for r in d["rows"]:
            if r["status"] == "POSSIBLY_FREE":
                assert r["free_chain_scans"] >= 2 and "CÓ THỂ trống" in r["status_label"]
            if r["status"] == "UNKNOWN":
                assert r["reason_text"]

    def test_link_speed_va_ly_do_phan_loai(self, cl1):
        s = sids(cl1)[0]
        cl1.run([s])
        d = cl1.get("/api/linkspeed?subnet=" + s)[1]
        by = {r["ip"]: r for r in d["rows"]}
        assert by["10.99.0.10"]["speed_mbps"] == 1000 and by["10.99.0.10"]["unknown_reason"] is None and by["10.99.0.10"]["port"] == "Gi1/0/1"
        unk = [r for r in d["rows"] if r["group"] == "UNKNOWN"]
        assert unk and all(r["speed_mbps"] is None and r["unknown_reason"] and r["reason_text"] for r in unk)
        assert {"NO_MAC", "PORT_MULTI_MAC", "PORT_ROLE_UPLINK"} <= {r["unknown_reason"] for r in unk}
        assert "KHÔNG phải lưu lượng" in d["note"] and d["source"]["snapshot_id"].startswith("ls-")

    def test_topology_khong_tu_xac_nhan_loop_va_giu_portgroup_HIS(self, cl1):
        s = sids(cl1)[0]
        cl1.run([s])
        st, raw = cl1.get("/api/topology?subnet=" + s)[0], cl1.req("/api/topology?subnet=" + s)[1].decode("utf-8")
        d = json.loads(raw)
        assert d["loop_assessment"]["state"] == "NOT_EVALUATED"
        assert "LOOP_CONFIRMED" not in raw and "LOOP_CANDIDATE" not in raw and "MAC_MOVE" not in raw
        g = d["port_groups"]
        assert len(g) == 1 and g[0]["kind"] == "ADMIN_DECLARED_PORT_GROUP" and g[0]["member_names"] == ["GE21", "GE22"] and g[0]["declared_by"] == "admin"
        assert g[0]["lag_confirmed_by_switch"] is False and "HIS" in g[0]["label"]
        assert {n["kind"] for n in d["nodes"]} >= {"ROUTER", "SWITCH", "UNKNOWN_BRANCH", "UNMANAGED_SWITCH", "ENDPOINT"}
        assert all(l["status"] in ("CONFIRMED", "LIKELY", "INSUFFICIENT_EVIDENCE", "CONFLICT", "UNKNOWN") for l in d["links"])
        assert d["source"]["discovery_scan_id"] and d["source"]["linkspeed_snapshot_id"]

    def test_nguon_topology_khop_nguon_cung_lan_chay(self, cl1):
        s = sids(cl1)[0]
        cl1.run([s])
        sn = cl1.get("/api/snapshot?subnet=" + s)[1]["snapshot"]
        d = cl1.get("/api/topology?subnet=" + s)[1]
        assert d["source"]["discovery_scan_id"] == sn["source_ids"]["discovery_scan_id"] and sn["source_ids"]["pinned"] is True

    def test_nhieu_subnet_thiet_bi_khong_mac_khong_bi_gop(self, cl2):
        ids = sids(cl2)
        j = cl2.run(ids)
        assert j["kind"] == "multi" and j["multi_snapshot_id"] and j["state"] == "SUCCESS"
        m = cl2.get("/api/multi")[1]
        assert m["available"] and m["integrity"] == "OK"
        devs = m["snapshot"]["global_devices"]
        mac = [d for d in devs if d["device_ref"] == "mac:02:00:00:00:00:0a"]
        assert len(mac) == 1 and len(mac[0]["memberships"]) == 2
        ip_only = [d for d in devs if d["identity_kind"] == "IP_ONLY"]
        assert len(ip_only) == 2 and len({d["device_ref"] for d in ip_only}) == 2 and all(len(d["subnets"]) == 1 for d in ip_only)
        assert m["snapshot"]["switch_subnets"]["sw-mau-1"] == ids
        assert cl2.get("/api/dashboard")[1]["multi"]["summary"]["subnets_run"] == 2

    def test_loi_mot_subnet_khong_lam_mat_subnet_khac(self, cl2, monkeypatch):
        ids = sids(cl2)
        cl2.ctl._disc._scripts.pop("10.99.1.0/24")                                     # subnet 2 het du lieu mau
        j = cl2.run(ids)
        assert j["state"] == "PARTIAL"
        by = {r["subnet_id"]: r for r in j["results"]}
        assert by[ids[0]]["overall_status"] == "COMPLETE" and by[ids[1]]["overall_status"] == "PARTIAL"
        assert cl2.get("/api/discovery?subnet=" + ids[0])[1]["available"] is True
        d2 = cl2.get("/api/discovery?subnet=" + ids[1])[1]
        assert d2["available"] is False and d2["status"] == "NOT AVAILABLE"
        a = cl2.get("/api/alerts")[1]
        assert any(x["level"] == "CRITICAL" and x["code"] == "STEP_FAILED" and x["subnet_id"] == ids[1] for x in a["alerts"])

    def test_het_du_lieu_mau_that_bai_ro_rang_va_thu_lai_an_toan(self, cl1):
        s = sids(cl1)[0]
        states = [cl1.run([s])["state"] for _ in range(9)]
        # lan 5 co loi do (PROBE_ERRORS trong fixture) -> PARTIAL; lan 8 het du lieu mau -> PARTIAL
        assert states == ["SUCCESS"] * 4 + ["PARTIAL"] + ["SUCCESS"] * 2 + ["PARTIAL"] * 2
        j = cl1.get("/api/job")[1]["job"]
        assert j["results"][0]["overall_status"] in ("PARTIAL", "FAILED")
        n = len(cl1.get("/api/history")[1]["snapshots"])
        assert cl1.run([s])["state"] in ("PARTIAL", "FAILED")                       # thu lai khong lam hong du lieu cu
        assert len(cl1.get("/api/history")[1]["snapshots"]) >= n
        d = cl1.get("/api/discovery?subnet=" + s)[1]
        assert d["available"] is False or d["source"]["scan_id"]


# =========================================================== canh bao
class TestAlerts:
    def test_muc_do_va_giai_thich(self, cl2):
        cl2.run(sids(cl2))
        a = cl2.get("/api/alerts")[1]
        assert set(a["counts"]) == {"CRITICAL", "WARNING", "INFO"} and a["counts"]["CRITICAL"] == 0
        assert a["counts"]["WARNING"] >= 2 and a["counts"]["INFO"] >= 1
        stale = [x for x in a["alerts"] if x["code"] == "INPUT_STALE_AT_CREATION"]
        assert len(stale) == 2 and all(x["level"] == "WARNING" and x["text"] and x["cidr"] for x in stale)
        gaps = [x for x in a["alerts"] if x["code"].startswith("DATA_GAP_")]
        assert gaps and all(x["level"] == "INFO" for x in gaps)
        assert [x["level"] for x in a["alerts"]] == sorted([x["level"] for x in a["alerts"]], key=lambda l: {"CRITICAL": 0, "WARNING": 1, "INFO": 2}[l])

    def test_snapshot_bi_sua_la_CRITICAL_toan_ven(self, cl1):
        s = sids(cl1)[0]
        cl1.run([s])
        d = cl1.ctl.store.read("integrated_" + s)
        d["snapshots"][-1]["overall_status"] = "FAILED"
        cl1.ctl.store.write("integrated_" + s, d)
        a = cl1.get("/api/alerts")[1]
        assert any(x["code"] == "INTEGRITY_ERROR" and x["level"] == "CRITICAL" for x in a["alerts"])
        assert cl1.get("/api/discovery?subnet=" + s)[1]["integrity"].startswith("ERROR")
        assert cl1.get("/api/dashboard")[1]["subnets"][0]["integrity"].startswith("ERROR")

    def test_co_CONFLICT_tu_co_du_lieu_co_san_va_nhan_trang_thai(self):
        def mk(flags):
            return {"snapshot": {"discovery_result": {"scan_id": "s1", "adapter": "fixture", "finished_at": "t", "complete": True, "arp_available": True,
                                                      "rows": [{"ip": "10.0.0.1", "status": "ACTIVE", "confidence": "HIGH", "reason": "R", "macs": [],
                                                                "hostnames": [], "flags": flags, "icmp_state": "x", "arp_state": "y", "probe_ok": True}]},
                                 "unified_devices": [], "module_status": {"discovery": {"status": "SUCCESS"}},
                                 "data_quality": {"inputs": {}}}, "steps": []}
        for f in ("MAC_SHARED_BY_MULTIPLE_IPS", "IP_CONFLICT_MULTI_MAC", "CONFLICT"):
            out = V.discovery_view(mk([f]))
            assert out["rows"][0]["conflict"] is True and out["conflicts"] == 1, f
        out = V.discovery_view(mk([]))
        assert out["rows"][0]["conflict"] is False and out["conflicts"] == 0
        assert "CÓ THỂ trống" in V.STATUS_LABEL["POSSIBLY_FREE"] and "chưa xác nhận" in V.STATUS_LABEL["POSSIBLY_FREE"]

    def test_dashboard_subnet_chua_chay_hien_NOT_AVAILABLE(self, cl1):
        d = cl1.get("/api/dashboard")[1]
        assert d["subnets"] and all(c["available"] is False and c["status"] == "NOT AVAILABLE" for c in d["subnets"])

    def test_ham_phan_loai_thuan(self):
        v = {"available": True, "integrity": "OK", "snapshot": {"overall_status": "FAILED", "module_status": {"configuration": {"status": "SUCCESS"}, "discovery": {"status": "FAILED", "reason": "x"},
             "linkspeed": {"status": "SKIPPED", "reason": "y"}, "topology": {"status": "PARTIAL", "reason": "z"}},
             "errors": [{"step": "discovery", "type": "DiscoveryError", "message": "m"}], "warnings": [{"step": "t", "code": "CODE_LA", "detail": "d"}],
             "topology_result": {"conflicts": [{"a": 1}], "data_gaps": []}, "unified_devices": [], "loop_assessment": {"state": "NOT_EVALUATED"}}}
        out = V.alerts_for({"subnet_id": "s", "cidr": "c"}, v)["alerts"]
        lv = {(a["code"], a["level"]) for a in out}
        assert ("SNAPSHOT_FAILED", "CRITICAL") in lv and ("STEP_FAILED", "CRITICAL") in lv and ("STEP_PARTIAL", "WARNING") in lv and ("STEP_SKIPPED", "INFO") in lv
        assert ("STEP_ERROR", "CRITICAL") in lv and ("CODE_LA", "WARNING") in lv and ("TOPOLOGY_CONFLICT", "WARNING") in lv


# =========================================================== bao cao
def _cells_safe(text):
    for row in csv.reader(io.StringIO(text)):
        for c in row:
            if c and c[0] in "=+-@\t\r" and not re.fullmatch(r"-?\d+(\.\d+)?", c):
                return False
    return True


class TestReports:
    def test_xuat_csv_json_moi_lan_mot_thu_muc_khong_ghi_de(self, cl2):
        ids = sids(cl2)
        cl2.run(ids)
        r1 = cl2.post("/api/export", {"scope": "subnet", "subnet_id": ids[0], "format": "csv"})[1]["files"]
        time.sleep(0.01)
        r2 = cl2.post("/api/export", {"scope": "subnet", "subnet_id": ids[0], "format": "csv"})[1]["files"]
        assert r1 and r2 and set(r1).isdisjoint(r2)
        r3 = cl2.post("/api/export", {"scope": "multi", "format": "json"})[1]["files"]
        assert len(r3) == 1 and r3[0].endswith(".json")
        files = cl2.get("/api/reports")[1]["files"]
        assert {f["path"] for f in files} >= set(r1) | set(r2) | set(r3)
        st, body, _ = cl2.req("/api/download?path=" + urllib.parse.quote(r1[0]))
        assert st == 200 and body.split(b",")[0]
        old = open(cl2.ctl.report_path(r1[0]), "rb").read()
        cl2.post("/api/export", {"scope": "subnet", "subnet_id": ids[0], "format": "csv"})
        assert open(cl2.ctl.report_path(r1[0]), "rb").read() == old
        j = json.loads(cl2.req("/api/download?path=" + urllib.parse.quote(r3[0]))[1].decode("utf-8"))
        assert j["loop_assessment"]["state"] == "NOT_EVALUATED" and len(j["subnets"]) == 2

    def test_xuat_khi_chua_co_snapshot(self, cl1):
        st, j = cl1.post("/api/export", {"scope": "subnet", "subnet_id": sids(cl1)[0], "format": "csv"})
        assert st == 422 and j["error"]["code"] == "EXPORT_FAILED"
        assert cl1.post("/api/export", {"scope": "multi", "format": "csv"})[0] == 422
        assert cl1.post("/api/export", {"scope": "x", "format": "csv"})[0] == 400
        assert cl1.post("/api/export", {"scope": "multi", "format": "xlsx"})[0] == 400
        assert cl1.post("/api/export", {"scope": "subnet", "subnet_id": "khong-co", "format": "csv"})[0] in (404, 400)

    def test_csv_chong_formula_injection(self, tmp_path):
        fx = tmp_path / "fx"
        shutil.copytree(FIX, fx)
        p = fx / "discovery_scans_10_99_0_0_24.json"
        t = p.read_text(encoding="utf-8").replace('"pc-10"', '"=HYPERLINK(\\"http://x\\",\\"a\\")"')
        assert "=HYPERLINK" in t
        p.write_text(t, encoding="utf-8")
        c = Client(mkctl(tmp_path, fixture_dir=str(fx)))
        try:
            c.post("/api/profile", {"profile": "multi"})
            ids = sids(c)
            assert c.run(ids)["state"] == "SUCCESS"
            files = c.post("/api/export", {"scope": "subnet", "subnet_id": ids[0], "format": "csv"})[1]["files"] + \
                c.post("/api/export", {"scope": "multi", "format": "csv"})[1]["files"]
            seen = False
            for f in files:
                txt = c.req("/api/download?path=" + urllib.parse.quote(f))[1].decode("utf-8")
                assert _cells_safe(txt), f
                seen = seen or "HYPERLINK" in txt
            assert seen
        finally:
            c.close()


# =========================================================== loi, gian doan, nhat ky, lich su
class TestFailuresAndHistory:
    def test_loi_service_khong_lo_bi_mat_va_job_FAILED(self, cl1, monkeypatch):
        from lnm.modules.integration.orchestrator import IntegratedService

        def boom(self, sid, now):
            raise RuntimeError("password=Hunter2SECRET community=publicXYZ token=abcDEF123456")
        monkeypatch.setattr(IntegratedService, "run", boom)
        j = cl1.run(sids(cl1))
        assert j["state"] == "FAILED" and j["error"]["type"] == "RuntimeError" and "Hunter2SECRET" not in json.dumps(j)
        log = open(os.path.join(cl1.ctl.log_dir, "lnm.log"), encoding="utf-8").read()
        for sec in ("Hunter2SECRET", "publicXYZ", "abcDEF123456"):
            assert sec not in log
        runlog = open(os.path.join(cl1.ctl.store_dir, "ui_runlog.json"), encoding="utf-8").read()
        assert "Hunter2SECRET" not in runlog
        monkeypatch.undo()
        assert cl1.run(sids(cl1))["state"] == "SUCCESS"                               # thu lai an toan

    def test_loi_lnm_duoc_ghi_thong_diep_da_loc(self, cl1, monkeypatch):
        from lnm.core.errors import StorageError
        from lnm.modules.integration.orchestrator import IntegratedService
        monkeypatch.setattr(IntegratedService, "run", lambda self, sid, now: (_ for _ in ()).throw(StorageError("hong password=Abc12345xyz")))
        j = cl1.run(sids(cl1))
        assert j["state"] == "FAILED" and j["error"]["type"] == "StorageError" and "Abc12345xyz" not in j["error"]["message"]

    def test_tien_trinh_bi_gian_doan_duoc_danh_dau(self, tmp_path):
        c = mkctl(tmp_path)
        c.select_profile("single")
        c.store.write("ui_runlog", {"runs": [{"run_id": "run-x", "state": "RUNNING", "subnet_ids": ["a"], "kind": "single", "started_at": "2026-12-14T10:00:00+07:00",
                                               "finished_at": None, "results": [], "multi_snapshot_id": None, "error": None}]})
        c.close()
        c2 = Client(mkctl(tmp_path))
        try:
            h = c2.get("/api/history")[1]
            r = [x for x in h["runs"] if x["run_id"] == "run-x"][0]
            assert r["state"] == "INTERRUPTED" and "KHÔNG đáng tin cậy" in r["error"]["message"]
        finally:
            c2.close()

    def test_khoi_dong_lai_khong_phat_lai_lan_quet_cu_va_khong_ghi_de_lich_su(self, tmp_path):
        c = Client(mkctl(tmp_path))
        c.post("/api/profile", {"profile": "single"})
        s = sids(c)[0]
        for _ in range(2):
            assert c.run([s])["state"] == "SUCCESS"
        before = c.get("/api/history")[1]["snapshots"]
        c.close()
        c2 = Client(mkctl(tmp_path))
        try:
            assert [x["snapshot_id"] for x in c2.get("/api/history")[1]["snapshots"]] == [x["snapshot_id"] for x in before]
            assert c2.run([s])["state"] == "SUCCESS"                                   # quet thu 3, khong loi 'thoi gian khong tang'
            after = c2.get("/api/history")[1]["snapshots"]
            assert len(after) == 3 and {x["snapshot_id"] for x in before} <= {x["snapshot_id"] for x in after}
        finally:
            c2.close()

    def test_lich_su_gom_thanh_cong_va_that_bai(self, cl1):
        s = sids(cl1)[0]
        cl1.run([s])
        cl1.ctl._disc._scripts.pop("10.99.0.0/24")
        cl1.run([s])
        runs = cl1.get("/api/history")[1]["runs"]
        assert [r["state"] for r in runs][:2] == ["PARTIAL", "SUCCESS"] or [r["state"] for r in runs][:2] == ["FAILED", "SUCCESS"]
        assert runs[0]["started_at"] >= runs[1]["started_at"]

    def test_gioi_han_nhat_ky_chay(self, cl1):
        c = cl1.ctl
        for i in range(AC.RUNLOG_KEEP + 5):
            c._append_log({"run_id": "r%04d" % i, "state": "SUCCESS", "subnet_ids": [], "kind": "single", "started_at": "x", "finished_at": "x", "results": [], "multi_snapshot_id": None, "error": None})
        assert len(c.store.read("ui_runlog")["runs"]) == AC.RUNLOG_KEEP


# =========================================================== subnet
class TestSubnets:
    def test_them_subnet_hop_le_va_khong_hop_le(self, cl1):
        assert cl1.post("/api/subnets", {"cidr": "10.99.2.0/24", "name": "Thử", "exclusions": ["10.99.2.1"]})[0] == 200
        assert cl1.post("/api/subnets", {"cidr": "khong-phai-cidr", "name": "x"})[0] == 400
        assert cl1.post("/api/subnets", {"cidr": "10.99.2.0/24", "name": "trung"})[0] == 400
        subs = cl1.get("/api/subnets")[1]["subnets"]
        new = [s for s in subs if s["cidr"] == "10.99.2.0/24"][0]
        assert new["has_fixture_data"] is False and new["exclusions"]
        j = cl1.run([new["subnet_id"]])                                               # khong co fixture -> that bai ro rang, khong sinh du lieu gia
        assert j["state"] in ("FAILED", "PARTIAL") and cl1.get("/api/discovery?subnet=" + new["subnet_id"])[1]["available"] is False

    def test_dat_loai_tru(self, cl1):
        s = sids(cl1)[0]
        assert cl1.post("/api/subnets/exclusions", {"subnet_id": s, "exclusions": ["10.99.0.5"]})[0] == 200
        assert cl1.post("/api/subnets/exclusions", {"subnet_id": "khong-co", "exclusions": []})[0] == 400
        cl1.run([s])
        d = cl1.get("/api/discovery?subnet=" + s)[1]
        assert [r for r in d["rows"] if r["ip"] == "10.99.0.5"][0]["status"] == "EXCLUDED"


# =========================================================== tat ung dung
class TestShutdown:
    def test_thoat_ung_dung(self, cl):
        assert cl.post("/api/shutdown", {})[0] == 200
        assert cl.srv.shutdown_requested.wait(5)   # may chu dat co SAU khi gui phan hoi (BL-02)
        assert cl.post("/api/shutdown", {}, token=False)[0] == 403


# =========================================================== trinh duyet that (Chromium + Playwright) - bo qua neu khong co
@pytest.fixture(scope="module")
def page(tmp_path_factory):
    if True:
        pytest.importorskip("playwright.sync_api", reason="can playwright de kiem thu giao dien tren trinh duyet")
        from playwright.sync_api import sync_playwright
        tmp = tmp_path_factory.mktemp("b")
        fx = tmp / "fx"
        shutil.copytree(FIX, fx)
        p = fx / "discovery_scans_10_99_0_0_24.json"
        p.write_text(p.read_text(encoding="utf-8").replace('"pc-10"', '"<img src=x onerror=window.__xss=1>"'), encoding="utf-8")
        cl = Client(AppController(str(tmp / "d"), fixture_dir=str(fx)))
        with sync_playwright() as pwr:
            try:
                b = pwr.chromium.launch()
            except Exception as e:                              # noqa: BLE001
                pytest.skip("khong co trinh duyet Chromium: %s" % type(e).__name__)
            pg = b.new_page(viewport={"width": 1400, "height": 900})
            pg.errors, pg.dialogs = [], []
            pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: pg.errors.append(str(e)))
            pg.on("dialog", lambda d: (pg.dialogs.append(d.message), d.dismiss()))
            pg.goto(cl.base + "/")
            pg.wait_for_selector("#nav a")
            yield pg, cl
            b.close()
        cl.close()


class TestBrowser:
    def test_dieu_huong_va_luong_day_du(self, page):
        pg, cl = page
        assert pg.inner_text("#modeBadge") == "Demo/Fixture"
        pg.click("[data-screen=dashboard]")
        pg.wait_for_selector("text=Chưa chọn dữ liệu fixture")
        pg.click("[data-screen=subnets]")
        pg.click("[data-profile=multi]")
        pg.wait_for_selector("text=10.99.1.0/24")
        pg.click("[data-screen=run]")
        pg.click("#runBtn")
        pg.wait_for_selector("text=Kết quả lần chạy gần nhất", timeout=60000)
        assert "SUCCESS" in pg.inner_text("#runOut")
        for s in ("dashboard", "discovery", "linkspeed", "topology", "alerts", "reports", "history", "settings"):
            pg.click("[data-screen=%s]" % s)
            pg.wait_for_timeout(300)
            assert len(pg.inner_text("#main")) > 30, s
            assert pg.eval_on_selector("#nav a.on", "e => e.dataset.screen") == s
        assert pg.errors == []

    def test_topology_ve_so_do_va_khong_loop(self, page):
        pg, _ = page
        pg.click("[data-screen=topology]")
        pg.wait_for_selector("svg [data-node]")
        assert pg.locator("svg [data-node]").count() >= 10 and pg.locator("svg .lk").count() >= 10
        assert "NOT_EVALUATED" in pg.inner_text("#main") and "HIS GE21+GE22" in pg.inner_text("#main")
        pg.locator("svg [data-node]").first.click()
        assert "node_id" in pg.inner_text("#topoDetail")

    def test_xss_ten_may_chi_hien_la_van_ban(self, page):
        pg, _ = page
        pg.click("[data-screen=discovery]")
        pg.wait_for_selector("#discTable tbody tr")
        pg.fill("#fQ", "img")
        pg.wait_for_timeout(200)
        assert "<img src=x" in pg.inner_text("#discTable")
        assert pg.locator("#main img").count() == 0 and pg.evaluate("window.__xss === undefined") and pg.dialogs == []

    def test_loc_trang_thai_va_NOT_AVAILABLE(self, page):
        pg, _ = page
        pg.click("[data-screen=discovery]")
        pg.wait_for_selector("#fStatus")
        pg.select_option("#fStatus", "ACTIVE")
        rows = pg.locator("#discTable tbody tr").count()
        assert 1 <= rows <= 10

    def test_xuat_bao_cao_tren_giao_dien(self, page):
        pg, cl = page
        pg.click("[data-screen=reports]")
        pg.select_option("#expScope", "subnet")
        pg.select_option("#expFmt", "csv")
        pg.click("#expBtn")
        pg.wait_for_selector("text=Đã xuất")
        assert cl.get("/api/reports")[1]["files"]
        assert pg.errors == []
