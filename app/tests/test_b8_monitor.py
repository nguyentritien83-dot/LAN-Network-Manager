"""B8.2: Giam sat (ping thiet bi do nguoi dung chon). Khong test nao ping that: ping duoc thay bang ham gia lap."""
import http.client
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.monitor import engine as E                              # noqa: E402
from lnm.modules.monitor import pinger as P                              # noqa: E402
from lnm.modules.monitor.service import MonitorService                   # noqa: E402
from lnm_ui.pinger import ping_once                                      # noqa: E402
from lnm_ui.app_core import AppController                                # noqa: E402
from lnm_ui.server import LnmServer                                      # noqa: E402

TZ = timezone(timedelta(hours=7))
OK = {"ok": True, "rtt_ms": 2.0, "error": None}
FAIL = {"ok": False, "rtt_ms": None, "error": "NO_REPLY"}


def ts(sec):
    return (datetime(2026, 12, 17, 8, 0, 0, tzinfo=TZ) + timedelta(seconds=sec)).isoformat(timespec="seconds")


def run(seq, params=None, st=None):
    p = params or E.MonitorParams()
    st = st or E.new_state()
    evs = []
    for i, (ok, rtt) in enumerate(seq):
        evs.append(E.step(st, p, ts(i * 10), ok, rtt))
    return st, evs


# ---------------------------------------------------------------- engine: mat ket noi
def test_chua_du_so_lan_that_bai_thi_chua_bao_mat():
    st, evs = run([(True, 2.0), (False, None), (False, None), (True, 2.0)])
    assert st["status"] == "UP" and not any(e for e in evs if any(x["kind"] == "DOWN" for x in e))


def test_mat_ket_noi_gio_mat_la_lan_that_bai_dau_tien_gio_co_lai_la_lan_thanh_cong_dau_tien():
    st, evs = run([(True, 2.0), (False, None), (False, None), (False, None), (False, None), (True, 2.0)])
    opened = [x for e in evs for x in e if x["op"] == "OPEN"]
    closed = [x for e in evs for x in e if x["op"] == "CLOSE"]
    assert len(opened) == 1 and opened[0]["kind"] == "DOWN" and opened[0]["started_at"] == ts(10)
    assert len(closed) == 1 and closed[0]["ended_at"] == ts(50) and st["status"] == "UP"


def test_trang_thai_ban_dau_unknown_va_len_up_khi_thanh_cong():
    st = E.new_state()
    assert st["status"] == "UNKNOWN"
    E.step(st, E.MonitorParams(), ts(0), True, 1.0)
    assert st["status"] == "UP"


def test_that_bai_ngay_tu_dau_van_can_du_so_lan():
    st, evs = run([(False, None)] * 3)
    assert st["status"] == "DOWN" and [x for e in evs for x in e][0]["started_at"] == ts(0)


def test_up_after_successes_hai_lan():
    p = E.MonitorParams(up_after_successes=2)
    st, evs = run([(False, None)] * 3 + [(True, 1.0), (False, None), (True, 1.0), (True, 1.0)], p)
    closes = [x for e in evs for x in e if x["op"] == "CLOSE"]
    assert len(closes) == 1 and closes[0]["ended_at"] == ts(50)           # chuoi thanh cong 2 lan lien tiep bat dau o giay 50


# ---------------------------------------------------------------- engine: do tre cao
def base_samples(n=20, rtt=10.0):
    return [(True, rtt)] * n


def test_do_tre_cao_bao_sau_3_mau_lien_tiep_va_nen_khong_bi_nhiem():
    st, evs = run(base_samples() + [(True, 50.0)] * 3)
    opens = [x for e in evs for x in e if x["op"] == "OPEN"]
    assert len(opens) == 1 and opens[0]["kind"] == "HIGH_LATENCY" and st["latency"] == "HIGH"
    assert len(st["baseline"]) == 20 and max(st["baseline"]) == 10.0         # mau cao khong vao nen
    assert "KHONG phai xac nhan" in opens[0]["detail"]["meaning"]


def test_khong_bao_khi_chua_du_mau_nen():
    st, evs = run(base_samples(10) + [(True, 500.0)] * 5)                       # moi 15 mau < 20: dang lay nen
    assert st["latency"] == "NO_BASELINE" and not [x for e in evs for x in e]


def test_giai_doan_lay_nen_chap_nhan_moi_mau_gioi_han_da_biet():
    # Gioi han da biet: neu su co xay ra NGAY trong luc lay nen thi mau cao vao nen (trung vi chi chiu duoc it mau ngoai le).
    st, _ = run(base_samples(19) + [(True, 500.0)])
    assert len(st["baseline"]) == 20 and st["latency"] == "NORMAL"


def test_dot_bien_don_le_khong_bao():
    st, evs = run(base_samples() + [(True, 50.0), (True, 50.0), (True, 10.0), (True, 50.0)])
    assert not [x for e in evs for x in e] and st["latency"] == "NORMAL"


def test_san_chenh_lech_toi_thieu_tranh_bao_gia_khi_nen_rat_nho():
    st, evs = run(base_samples(20, 1.0) + [(True, 10.0)] * 5)                  # 10 ms < 1+20: khong bao
    assert not [x for e in evs for x in e]
    st, evs = run(base_samples(20, 1.0) + [(True, 25.0)] * 3)
    assert len([x for e in evs for x in e]) == 1


def test_het_do_tre_cao_sau_3_mau_binh_thuong():
    st, evs = run(base_samples() + [(True, 50.0)] * 3 + [(True, 10.0)] * 3)
    kinds = [(x["op"], x["kind"]) for e in evs for x in e]
    assert kinds == [("OPEN", "HIGH_LATENCY"), ("CLOSE", "HIGH_LATENCY")] and st["latency"] == "NORMAL"


def test_mat_ket_noi_lam_het_do_tre_cao():
    st, evs = run(base_samples() + [(True, 50.0)] * 3 + [(False, None)] * 3)
    flat = [(x["op"], x["kind"], x.get("reason")) for e in evs for x in e]
    assert ("CLOSE", "HIGH_LATENCY", "SUPERSEDED_BY_DOWN") in flat and ("OPEN", "DOWN", None) in flat and st["status"] == "DOWN"


def test_thanh_cong_khong_co_rtt_khong_lam_hong_nen():
    st, _ = run(base_samples() + [(True, None)] * 5)
    assert len(st["baseline"]) == 20 and st["status"] == "UP"


def test_tham_so_hop_le_va_khong_hop_le():
    p = E.params_from_dict({"interval_s": 30, "autostart": True})
    assert p.interval_s == 30 and p.autostart is True
    for bad in ({"interval_s": 1}, {"interval_s": True}, {"x": 1}, {"autostart": 1}, {"latency_factor": 0.5},
                {"baseline_min_samples": 100, "baseline_window": 50}, {"interval_s": 10.5}, {"timeout_ms": "5"}):
        with pytest.raises(ValueError):
            E.params_from_dict(bad)


# ---------------------------------------------------------------- pinger
def test_phan_tich_rtt_da_ngon_ngu():
    assert P.parse_rtt("Reply from 192.168.1.1: bytes=32 time=12ms TTL=64") == 12.0
    assert P.parse_rtt("Reply from 192.168.1.1: bytes=32 time<1ms TTL=64") == 0.5
    assert P.parse_rtt("64 bytes from 10.0.0.1: icmp_seq=1 ttl=64 time=0.045 ms") == 0.045
    assert P.parse_rtt("Trả lời từ 10.0.0.1: bytes=32 thời gian=3ms TTL=63") == 3.0
    assert P.parse_rtt("Reply: time=0,5 ms") == 0.5
    assert P.parse_rtt("Request timed out.") is None


@pytest.mark.parametrize("ip", ["192.168.1.10", "10.0.0.1", "172.16.5.4", "172.31.255.254", "127.0.0.1"])
def test_ip_hop_le(ip):
    assert P.validate_ip(ip) == ip


@pytest.mark.parametrize("ip", ["8.8.8.8", "172.32.0.1", "192.168.1.1; rm -rf /", "192.168.1.1 && dir", "010.0.0.1", "192.168.1", "224.0.0.1",
                                "0.0.0.0", "::1", "-c 1 x", "192.168.1.1 ", "", None, 5, "192.168.1.256", "localhost", "192.168.1.1\n8.8.8.8"])
def test_ip_bi_tu_choi(ip):
    with pytest.raises(ValueError):
        P.validate_ip(ip)


def test_lenh_ping_co_dinh_khong_shell():
    assert P.build_command("192.168.1.1", 2000, "nt") == ["ping", "-n", "1", "-w", "2000", "192.168.1.1"]
    assert P.build_command("192.168.1.1", 2500, "posix") == ["ping", "-c", "1", "-W", "3", "192.168.1.1"]


class Proc:
    def __init__(self, rc, out):
        self.returncode, self.stdout = rc, out


def test_ping_once_ket_qua():
    calls = []

    def runner(cmd, **kw):
        calls.append((cmd, kw))
        return Proc(0, b"Reply from 192.168.1.1: bytes=32 time=7ms TTL=64")
    assert ping_once("192.168.1.1", 2000, runner, "nt") == {"ok": True, "rtt_ms": 7.0, "error": None}
    assert isinstance(calls[0][0], list) and "shell" not in calls[0][1] and calls[0][1]["timeout"] > 2


def test_windows_unreachable_ma_thoat_0_van_la_that_bai():
    r = ping_once("192.168.1.1", 2000, lambda c, **k: Proc(0, b"Reply from 192.168.1.5: Destination host unreachable."), "nt")
    assert r["ok"] is False and r["error"] == "NO_REPLY"


def test_that_bai_timeout_va_loi_cong_cu():
    assert ping_once("192.168.1.1", 2000, lambda c, **k: Proc(1, b"Request timed out."), "nt")["error"] == "NO_REPLY"

    def to(c, **k):
        raise subprocess.TimeoutExpired(c, 1)
    assert ping_once("192.168.1.1", 2000, to, "nt")["error"] == "TIMEOUT"

    def nf(c, **k):
        raise FileNotFoundError("ping")
    assert ping_once("192.168.1.1", 2000, nf, "nt")["error"] == "TOOL_ERROR"


def test_ip_doc_hai_khong_bao_gio_toi_runner():
    called = []
    with pytest.raises(ValueError):
        ping_once("8.8.8.8; calc", 2000, lambda c, **k: called.append(c), "nt")
    assert not called


# ---------------------------------------------------------------- service
class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 17, 8, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t

    def adv(self, s=10):
        self.t += timedelta(seconds=s)


def mk(tmp_path, seq=None):
    clock = Clock()
    box = {"seq": list(seq or [])}

    def ping(ip, timeout):
        return box["seq"].pop(0) if box["seq"] else OK
    return MonitorService(str(tmp_path), ping_fn=ping, now_fn=clock), clock, box


def test_chu_trinh_mat_ket_noi_luu_gio_mat_gio_co_lai_va_bat_khoi_dong_lai(tmp_path):
    s, clock, _ = mk(tmp_path, [OK] + [FAIL] * 3 + [OK])
    s.add_target("Router", "192.168.1.1", "router")
    for _ in range(5):
        s.tick(); clock.adv(10)
    inc = s.incidents
    assert len(inc) == 1 and inc[0]["kind"] == "DOWN" and inc[0]["started_at"] == "2026-12-17T08:00:10+07:00"
    assert inc[0]["ended_at"] == "2026-12-17T08:00:40+07:00" and inc[0]["duration_s"] == 30
    s2 = MonitorService(str(tmp_path), ping_fn=lambda *a: OK, now_fn=clock)          # khoi dong lai: van con lich su
    assert s2.incidents[0]["duration_s"] == 30 and s2.targets[0]["ip"] == "192.168.1.1"


def test_loi_cong_cu_khong_bi_tinh_la_mat_ket_noi(tmp_path):
    tool = {"ok": False, "rtt_ms": None, "error": "TOOL_ERROR"}
    s, clock, _ = mk(tmp_path, [OK] + [tool] * 5)
    s.add_target("R", "192.168.1.1")
    for _ in range(6):
        s.tick(); clock.adv()
    assert s.incidents == [] and s.summary()["tool_error"]


def test_ham_ping_nem_ngoai_le_khong_lam_sap_vong(tmp_path):
    def boom(ip, t):
        raise RuntimeError("x")
    s = MonitorService(str(tmp_path), ping_fn=boom, now_fn=Clock())
    s.add_target("R", "192.168.1.1")
    s.tick()
    assert s.incidents == []


def test_xac_nhan_tat_chuong_nhung_su_co_van_mo(tmp_path):
    s, clock, _ = mk(tmp_path, [FAIL] * 3)
    s.add_target("HIS", "192.168.1.20", "may_chu_his")
    for _ in range(3):
        s.tick(); clock.adv()
    assert s.summary()["unacked_down"] == 1 and s.summary()["down"] == 1
    assert s.ack("all") == 1
    sm = s.summary()
    assert sm["unacked_down"] == 0 and sm["down"] == 1
    with pytest.raises(KeyError):
        s.ack("i-999999")


def test_xoa_tat_dat_lai_nen_dong_su_co(tmp_path):
    s, clock, _ = mk(tmp_path, [FAIL] * 3)
    t = s.add_target("A", "192.168.1.30")
    for _ in range(3):
        s.tick(); clock.adv()
    s.set_enabled(t["id"], False)
    assert s.incidents[0]["ended_at"] is not None and s.incidents[0]["end_reason"] == "MONITORING_DISABLED"
    s.remove_target(t["id"])
    assert s.targets == [] and s.incidents                                           # lich su van con
    with pytest.raises(KeyError):
        s.remove_target("t-999")


def test_dat_lai_nen_dong_su_co_do_tre(tmp_path):
    s, clock, box = mk(tmp_path, [{"ok": True, "rtt_ms": 10.0, "error": None}] * 20 + [{"ok": True, "rtt_ms": 90.0, "error": None}] * 3)
    t = s.add_target("SW", "192.168.1.2", "switch")
    for _ in range(23):
        s.tick(); clock.adv()
    assert [i["kind"] for i in s.incidents] == ["HIGH_LATENCY"] and s.incidents[0]["ended_at"] is None
    s.reset_baseline(t["id"])
    assert s.incidents[0]["end_reason"] == "BASELINE_RESET" and s.view()["targets"][0]["latency"] == "NO_BASELINE"


def test_them_thiet_bi_kiem_tra(tmp_path):
    s, _, _ = mk(tmp_path)
    s.add_target("A", "192.168.1.1")
    for args in (("B", "192.168.1.1"), ("B", "8.8.8.8"), ("", "192.168.1.2"), ("x" * 61, "192.168.1.2"), ("B", "192.168.1.2", "bogus"), (5, "192.168.1.2")):
        with pytest.raises(ValueError):
            s.add_target(*args)
    for i in range(2, 101):
        s.add_target("n%d" % i, "10.0.%d.%d" % (i // 250, i % 250 + 1))
    assert len(s.targets) == 100
    with pytest.raises(ValueError):
        s.add_target("over", "10.9.9.9")


def test_tep_luu_tru_hong_duoc_khoi_phuc(tmp_path):
    (tmp_path / "monitor.json").write_text("{not json", encoding="utf-8")
    s, _, _ = mk(tmp_path)
    assert s.load_problem and os.path.exists(str(tmp_path / "monitor.json.corrupt"))
    s.add_target("A", "192.168.1.1")
    assert json.loads((tmp_path / "monitor.json").read_text(encoding="utf-8"))["version"] == 1


def test_gioi_han_su_co_da_dong(tmp_path):
    s, clock, box = mk(tmp_path)
    s.update_params({"max_closed_incidents": 50})
    s.add_target("A", "192.168.1.1")
    for _ in range(60):
        box["seq"] = [FAIL] * 3 + [OK]
        for _ in range(4):
            s.tick(); clock.adv()
    assert len([i for i in s.incidents if i["ended_at"]]) == 50


def test_vong_nen_chay_va_dung(tmp_path):
    s, _, _ = mk(tmp_path)
    s.add_target("A", "192.168.1.1")
    s.start()
    deadline = time.time() + 5
    while time.time() < deadline and s.last_tick_at is None:
        time.sleep(0.05)
    assert s.running and s.last_tick_at
    s.stop()
    assert not s.running


def test_mac_dinh_tat_khong_tu_ping(tmp_path):
    s, _, _ = mk(tmp_path)
    assert not s.running and s.params.autostart is False


# ---------------------------------------------------------------- API
def mkctl(tmp_path):
    ctl = AppController(str(tmp_path / "d"))
    clock = Clock()
    box = {"r": OK}
    ctl.monitor()._ping = lambda ip, t: box["r"]
    ctl.monitor()._now = clock
    return ctl, box, clock


class Api:
    def __init__(self, ctl):
        self.ctl, self.srv = ctl, LnmServer(ctl, 0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def call(self, method, path, body=None, token=True):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.port, timeout=15)
        h = {}
        data = None
        if body is not None:
            data = json.dumps(body)
            h["Content-Type"] = "application/json"
        if token:
            h["X-LNM-Token"] = self.srv.token
        c.request(method, path, data, h)
        r = c.getresponse()
        out = json.loads(r.read().decode("utf-8") or "{}")
        c.close()
        return r.status, out

    def close(self):
        self.srv.shutdown(); self.srv.server_close(); self.ctl.close()


@pytest.fixture
def api(tmp_path):
    ctl, box, clock = mkctl(tmp_path)
    a = Api(ctl)
    a.box, a.clock = box, clock
    yield a
    a.close()


def test_api_them_xem_xoa_thiet_bi(api):
    st, j = api.call("POST", "/api/monitor/target", {"name": "Router A", "ip": "192.168.1.1", "group": "router"})
    assert st == 200 and j["id"].startswith("t-")
    st, j = api.call("GET", "/api/monitor")
    assert st == 200 and j["targets"][0]["name"] == "Router A" and j["summary"]["running"] is False
    st, j2 = api.call("POST", "/api/monitor/target/delete", {"id": j["targets"][0]["id"]})
    assert st == 200 and api.call("GET", "/api/monitor")[1]["targets"] == []
    assert api.call("POST", "/api/monitor/target/delete", {"id": "t-404"})[0] == 404


def test_api_tu_choi_du_lieu_xau_va_thieu_token(api):
    assert api.call("POST", "/api/monitor/target", {"name": "x", "ip": "8.8.8.8"})[0] == 400
    assert api.call("POST", "/api/monitor/target", {"name": "x", "ip": "192.168.1.1; dir"})[0] == 400
    assert api.call("POST", "/api/monitor/params", {"interval_s": 1})[0] == 400
    assert api.call("POST", "/api/monitor/params", {"bogus": 1})[0] == 400
    st, j = api.call("POST", "/api/monitor/target", {"name": "x", "ip": "192.168.1.1"}, token=False)
    assert st == 403 and j["error"]["code"] == "BAD_TOKEN"
    assert api.call("POST", "/api/monitor/start", {}, token=False)[0] == 403


def test_api_mat_ket_noi_bao_dong_va_xac_nhan(api):
    api.call("POST", "/api/monitor/target", {"name": "PACS", "ip": "192.168.1.50", "group": "pacs"})
    api.box["r"] = FAIL
    for _ in range(3):
        api.ctl.monitor().tick(); api.clock.adv()
    st, s = api.call("GET", "/api/monitor/summary")
    assert st == 200 and s["unacked_down"] == 1 and s["unacked"][0]["name"] == "PACS"
    assert api.call("POST", "/api/monitor/ack", {"id": "all"})[1]["acknowledged"] == 1
    assert api.call("GET", "/api/monitor/summary")[1]["unacked_down"] == 0
    api.box["r"] = OK
    api.ctl.monitor().tick()
    v = api.call("GET", "/api/monitor")[1]
    assert v["incidents"][0]["ended_at"] is not None and v["summary"]["down"] == 0


def test_api_bat_dau_dung_va_tham_so(api):
    st, s = api.call("POST", "/api/monitor/start", {})
    assert st == 200 and s["running"] is True
    assert api.call("POST", "/api/monitor/stop", {})[1]["running"] is False
    assert api.call("POST", "/api/monitor/params", {"interval_s": 30})[1]["params"]["interval_s"] == 30
    assert api.call("GET", "/api/monitor")[1]["params"]["interval_s"] == 30


# ---------------------------------------------------------------- chinh sach tinh
def test_chinh_sach_tinh_lnm_khong_chay_lenh_he_thong_chi_lnm_ui_pinger():
    import ast
    base = os.path.join(ROOT, "lnm", "modules", "monitor")
    for fn in os.listdir(base):
        if not fn.endswith(".py"):
            continue
        with open(os.path.join(base, fn), encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
        imps = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                imps |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module:
                imps.add(n.module.split(".")[0])
        assert not (imps & {"socket", "subprocess", "requests", "urllib", "http", "pysnmp", "paramiko", "ftplib", "telnetlib", "smtplib", "ctypes"}), (fn, imps)
        assert "subprocess" not in src and "shell=True" not in src and "os.system" not in src and "Popen(" not in src, fn
    with open(os.path.join(ROOT, "lnm_ui", "pinger.py"), encoding="utf-8") as f:
        ui = f.read()
    assert "shell=True" not in ui and "os.system" not in ui and "Popen(" not in ui and ui.count("runner(") == 1
    tree = ast.parse(ui)
    imps = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imps |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert imps <= {"os", "subprocess", "typing", "lnm"}, imps                       # ngoai le hep: chi chay `ping`, khong thu vien mang
    assert 'build_command' in ui and "validate_ip(ip)" in ui                         # dia chi luon duoc kiem tra truoc khi chay


# ---------------------------------------------------------------- trinh duyet that
def test_giao_dien_bao_do_va_am_thanh(tmp_path):
    pytest.importorskip("playwright.sync_api", reason="can playwright")
    from playwright.sync_api import sync_playwright
    ctl, box, clock = mkctl(tmp_path)
    a = Api(ctl)
    base = "http://127.0.0.1:%d/" % a.srv.port
    try:
        with sync_playwright() as pw:
            try:
                b = pw.chromium.launch()
            except Exception as e:                                  # noqa: BLE001
                pytest.skip("khong co Chromium: %s" % type(e).__name__)
            pg = b.new_page(viewport={"width": 1300, "height": 900})
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.on("dialog", lambda d: d.accept())
            pg.add_init_script("""window.__beeps = 0;
              window.AudioContext = class { constructor(){ this.currentTime = 0; this.destination = {}; }
                resume(){ return Promise.resolve(); }
                createGain(){ return {gain: {}, connect(){}}; }
                createOscillator(){ return {frequency: {}, connect(){}, start(){ window.__beeps++; }, stop(){}}; } };""")
            pg.goto(base)
            pg.wait_for_selector("#nav a")
            pg.click("[data-screen=monitor]")
            pg.wait_for_selector("#monAdd")
            pg.fill("#monName", "Máy chủ HIS"); pg.fill("#monIp", "192.168.1.20"); pg.select_option("#monGroup", "may_chu_his")
            pg.click("#monAdd")
            pg.wait_for_selector("#monTargets tbody tr")
            assert "Máy chủ HIS" in pg.inner_text("#monTargets")
            pg.fill("#monIp", "8.8.8.8"); pg.fill("#monName", "Công cộng"); pg.click("#monAdd")
            pg.wait_for_selector("text=Chi cho phep dia chi mang noi bo")                     # ip cong cong bi tu choi, co thong bao
            box["r"] = FAIL
            for _ in range(3):
                ctl.monitor().tick(); clock.adv()
            pg.wait_for_selector("#alarmBar:not([hidden])", timeout=10000)
            assert "MẤT KẾT NỐI" in pg.inner_text("#alarmBar") and "Máy chủ HIS" in pg.inner_text("#alarmBar")
            assert "MẤT KẾT NỐI" in pg.inner_text("#monTargets")
            pg.click("#alarmBar >> text=Bật âm thanh")
            pg.wait_for_function("window.__beeps > 0", timeout=8000)
            pg.click("#alarmBar >> text=Đã biết")
            pg.wait_for_selector("#alarmBar", state="hidden", timeout=10000)
            box["r"] = OK
            ctl.monitor().tick()
            pg.wait_for_selector("#monIncidents tbody tr")
            deadline = time.time() + 12                                                      # cho lan lam moi 3 giay cua giao dien
            while time.time() < deadline and "chưa có lại" in pg.inner_text("#monIncidents"):
                pg.wait_for_timeout(300)
            assert "đã biết" in pg.inner_text("#monIncidents")
            assert errs == []
            b.close()
    finally:
        a.close()
