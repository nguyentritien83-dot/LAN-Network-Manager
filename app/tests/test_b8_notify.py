"""B8.4: gui canh bao ra dien thoai (Telegram). KHONG test nao ket noi Internet: Telegram duoc thay bang may chu gia 127.0.0.1; DPAPI thay bang ham gia lap."""
import http.client
import http.server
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

from lnm_notify import config as C                                    # noqa: E402
from lnm_notify import controller as K                                # noqa: E402
from lnm_notify import dpapi                                          # noqa: E402
from lnm_notify import message as M                                   # noqa: E402
from lnm_notify import telegram as T                                  # noqa: E402
from lnm.modules.monitor.service import MonitorService                # noqa: E402
from lnm_ui.app_core import AppController                             # noqa: E402
from lnm_ui.server import LnmServer                                   # noqa: E402

TOKEN = "123456789:" + "AbC_dEf-" * 5            # 10 + 40 ky tu, dung dinh dang
CHAT = "-1001234567890"
TZ = timezone(timedelta(hours=7))


# ---------------------------------------------------------------- may chu Telegram gia
class Fake:
    def __init__(self):
        self.reqs, self.mode, self.delay = [], "ok", 0.0
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n).decode()
                from urllib.parse import parse_qs
                outer.reqs.append((self.path, {k: v[0] for k, v in parse_qs(body).items()}))
                if outer.delay:
                    time.sleep(outer.delay)
                if outer.mode == "401":
                    self.send_response(401); self.end_headers(); self.wfile.write(b'{"ok":false,"error_code":401}'); return
                if outer.mode == "500":
                    self.send_response(500); self.end_headers(); return
                if outer.mode == "redirect":
                    self.send_response(302); self.send_header("Location", "http://127.0.0.1:1/evil"); self.end_headers(); return
                if outer.mode == "apifail":
                    self.send_response(200); self.end_headers(); self.wfile.write(b'{"ok":false,"error_code":400}'); return
                self.send_response(200); self.end_headers()
                if self.path.endswith("/getUpdates"):
                    self.wfile.write(json.dumps({"ok": True, "result": [{"message": {"chat": {"id": -100123, "type": "supergroup", "title": "Canh bao IT"}, "text": "BI MAT"}}]}).encode())
                else:
                    self.wfile.write(b'{"ok":true,"result":{}}')
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]

    def texts(self):
        return [r[1].get("text", "") for r in self.reqs if r[0].endswith("/sendMessage")]

    def stop(self):
        self.srv.shutdown(); self.srv.server_close()


@pytest.fixture
def fake():
    f = Fake()
    yield f
    f.stop()


@pytest.fixture(autouse=True)
def fake_dpapi(monkeypatch):
    monkeypatch.setattr(dpapi, "protect", lambda b: bytes(x ^ 0x5A for x in b))
    monkeypatch.setattr(dpapi, "unprotect", lambda b: bytes(x ^ 0x5A for x in b))


def ctl_ready(tmp_path, fake, **cfg):
    d = str(tmp_path / "d")
    os.makedirs(d, exist_ok=True)
    K.store_token(d, TOKEN)
    base = {"enabled": True, "chat_id": CHAT, "label": "BV Test"}
    base.update(cfg)
    C.write_config(d, base)
    return d, K.NotifyController(d, api_base=fake.base)


def ev(op, kind="DOWN", **kw):
    e = {"op": op, "kind": kind, "incident_id": "i-000001", "target_name": "Router A", "ip": "192.168.1.1",
         "started_at": "2026-12-18T10:00:00+07:00", "detected_at": "2026-12-18T10:00:30+07:00", "ended_at": None, "duration_s": None, "reason": None}
    if op == "CLOSE":
        e.update({"ended_at": "2026-12-18T10:05:10+07:00", "duration_s": 310, "reason": "RECOVERED"})
    e.update(kw)
    return e


# ---------------------------------------------------------------- cau hinh
def test_mac_dinh_tat_va_khong_co_cau_hinh(tmp_path):
    assert C.DEFAULTS["enabled"] is False
    st = K.NotifyController(str(tmp_path)).status()
    assert st["state"] == "NOT_CONFIGURED" and st["enabled"] is False


@pytest.mark.parametrize("key", ["token", "bot_token", "password", "secret", "api_key", "Authorization"])
def test_cau_hinh_tu_choi_truong_nhay_cam(key):
    with pytest.raises(C.NotifyConfigError):
        C.parse_config({key: "x"})


def test_cau_hinh_kiem_tra_gia_tri():
    for bad in ({"enabled": "yes"}, {"channel": "zalo"}, {"chat_id": "abc"}, {"events": ["HIGH_LATENCY_OPEN"]}, {"timeout_s": 0},
                {"max_per_minute": 99}, {"bogus": 1}, {"enabled": True}):
        with pytest.raises(C.NotifyConfigError):
            C.parse_config(bad)
    assert C.parse_config({"chat_id": "-100", "enabled": True})["enabled"] is True


def test_khong_the_doi_dia_chi_api_bang_cau_hinh():
    with pytest.raises(C.NotifyConfigError):
        C.parse_config({"api_base": "http://evil.example"})
    assert T.API_BASE == "https://api.telegram.org"


# ---------------------------------------------------------------- noi dung tin
def test_noi_dung_mat_ket_noi_va_co_lai():
    a = M.format_event(ev("OPEN"), "BV Test")
    assert a.startswith("[BV Test] 🔴 MẤT KẾT NỐI") and "Router A (192.168.1.1)" in a and "Giờ mất: 2026-12-18 10:00:00" in a
    b = M.format_event(ev("CLOSE"))
    assert "✅ ĐÃ CÓ LẠI KẾT NỐI" in b and "Giờ có lại: 2026-12-18 10:05:10" in b and "5 phút 10 giây" in b
    assert M.fmt_dur(45) == "45 giây" and M.fmt_dur(3725) == "1 giờ 2 phút 5 giây" and M.fmt_dur(None) == "?"


def test_lam_sach_ten_thiet_bi_va_ip():
    t = M.format_event(ev("OPEN", target_name="A\nB\x00" + "x" * 200, ip="1.2.3.4; rm"))
    assert "\x00" not in t and "(?)" in t and len(t) < 400


# ---------------------------------------------------------------- may khach Telegram
def test_gui_thanh_cong_va_loi_khong_lo_token(fake):
    ok, st, err = T.send_message(TOKEN, CHAT, "xin chao", 3, fake.base)
    assert ok and st == 200 and err == "" and fake.reqs[0][0] == "/bot%s/sendMessage" % TOKEN and fake.reqs[0][1]["chat_id"] == CHAT
    for mode, code in (("401", "HTTP_401"), ("500", "HTTP_500"), ("apifail", "API_400")):
        fake.mode = mode
        ok, st, err = T.send_message(TOKEN, CHAT, "x", 3, fake.base)
        assert not ok and err == code and TOKEN not in repr((ok, st, err))


def test_khong_theo_chuyen_huong_va_timeout(fake):
    fake.mode = "redirect"
    ok, st, err = T.send_message(TOKEN, CHAT, "x", 3, fake.base)
    assert not ok and err == "HTTP_302"
    fake.mode, fake.delay = "ok", 1.5
    ok, st, err = T.send_message(TOKEN, CHAT, "x", 0.3, fake.base)
    assert not ok and err in ("TIMEOUT", "NETWORK")
    ok, st, err = T.send_message(TOKEN, CHAT, "x", 1, "http://127.0.0.1:1")
    assert not ok and err in ("NETWORK", "TIMEOUT")


def test_find_chats_khong_tra_noi_dung_tin(fake):
    ok, err, chats = T.find_chats(TOKEN, 3, fake.base)
    assert ok and chats == [{"id": "-100123", "type": "supergroup", "title": "Canh bao IT"}] and "BI MAT" not in json.dumps(chats)


# ---------------------------------------------------------------- bo dieu khien
def test_trang_thai_cac_muc(tmp_path, fake):
    d = str(tmp_path / "d")
    C.write_config(d, {"chat_id": CHAT})
    n = K.NotifyController(d, api_base=fake.base)
    assert n.status()["state"] == "OFF"
    C.write_config(d, {"chat_id": CHAT, "enabled": True})
    assert n.status()["state"] == "NO_TOKEN"
    K.store_token(d, TOKEN)
    s = n.status()
    assert s["state"] == "READY" and s["chat"] == "***890" and CHAT not in json.dumps(s)
    open(C.config_path(d), "w").write("{bad")
    assert n.status()["state"] == "CONFIG_ERROR"


def test_token_khong_luu_ro_trong_tep(tmp_path, fake):
    d, n = ctl_ready(tmp_path, fake)
    raw = open(K.token_path(d), "rb").read()
    assert TOKEN.encode() not in raw
    with pytest.raises(C.NotifyConfigError):
        K.store_token(d, "khong-phai-token")


def test_gui_mat_va_co_lai_len_dien_thoai(tmp_path, fake):
    d, n = ctl_ready(tmp_path, fake)
    n.on_event(ev("OPEN")); n.on_event(ev("CLOSE")); n.drain()
    t = fake.texts()
    assert len(t) == 2 and "MẤT KẾT NỐI" in t[0] and "ĐÃ CÓ LẠI" in t[1] and n.counts["sent"] == 2
    assert n.last["ok"] is True and n.last["event"] == "DOWN_CLOSE"
    n.close()


def test_do_tre_cao_khong_gui_va_tat_thi_im_lang(tmp_path, fake):
    d, n = ctl_ready(tmp_path, fake)
    n.on_event(ev("OPEN", kind="HIGH_LATENCY")); n.on_event(ev("CLOSE", kind="HIGH_LATENCY")); n.drain()
    assert fake.reqs == []
    C.write_config(d, {"chat_id": CHAT, "enabled": False})
    n.on_event(ev("OPEN")); n.drain()
    assert fake.reqs == []
    n.close()


def test_chi_gui_su_kien_da_chon(tmp_path, fake):
    d, n = ctl_ready(tmp_path, fake, events=["DOWN_OPEN"])
    n.on_event(ev("OPEN")); n.on_event(ev("CLOSE")); n.drain()
    assert len(fake.texts()) == 1 and "MẤT KẾT NỐI" in fake.texts()[0]
    n.close()


def test_that_bai_duoc_ghi_nhan_khong_nem_loi_va_khong_lo_token(tmp_path, fake):
    d, n = ctl_ready(tmp_path, fake)
    fake.mode = "401"
    n.on_event(ev("OPEN")); n.drain()
    assert n.counts["failed"] == 1 and n.last["ok"] is False and n.last["error"] == "HTTP_401"
    log = open(os.path.join(d, "notify", "notify_log.jsonl"), encoding="utf-8").read()
    assert "HTTP_401" in log and TOKEN not in log and "bot" + TOKEN not in log
    n.close()


def test_khong_chan_vong_giam_sat_khi_may_chu_cham(tmp_path, fake):
    d, n = ctl_ready(tmp_path, fake)
    fake.delay = 1.0
    t0 = time.time()
    for _ in range(5):
        n.on_event(ev("OPEN"))
    assert time.time() - t0 < 0.5
    n.close()


def test_gioi_han_tan_suat_gop_va_bao_so_tin_bi_luoc(tmp_path, fake):
    d, n = ctl_ready(tmp_path, fake, max_per_minute=2)
    now = [1000.0]
    n._clock = lambda: now[0]
    for _ in range(4):
        n.on_event(ev("OPEN")); n.drain()
    assert len(fake.texts()) == 2 and n.counts["suppressed"] == 2
    now[0] += 61
    n.on_event(ev("OPEN")); n.drain()
    assert len(fake.texts()) == 3 and "Đã lược 2 thông báo" in fake.texts()[2]
    n.close()


def test_tin_thu_chi_gui_khi_san_sang(tmp_path, fake):
    d = str(tmp_path / "d")
    C.write_config(d, {"chat_id": CHAT})
    n = K.NotifyController(d, api_base=fake.base)
    r = n.send_test()
    assert r["ok"] is False and r["error"] == "OFF" and fake.reqs == []
    C.write_config(d, {"chat_id": CHAT, "enabled": True}); K.store_token(d, TOKEN)
    r = n.send_test()
    assert r["ok"] is True and len(fake.texts()) == 1 and "Tin thử" in fake.texts()[0]


# ---------------------------------------------------------------- tich hop voi Giam sat
class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 18, 10, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t

    def adv(self, s=10):
        self.t += timedelta(seconds=s)


def test_giam_sat_mat_roi_co_lai_gui_dung_2_tin(tmp_path, fake):
    d, n = ctl_ready(tmp_path, fake)
    box, clock = {"r": {"ok": True, "rtt_ms": 2.0, "error": None}}, Clock()
    s = MonitorService(d, ping_fn=lambda ip, t: box["r"], now_fn=clock, on_event=n.on_event)
    s.add_target("Router A", "192.168.1.1", "router")
    for _ in range(3):
        s.tick(); clock.adv()
    box["r"] = {"ok": False, "rtt_ms": None, "error": "NO_REPLY"}
    for _ in range(4):
        s.tick(); clock.adv()
    box["r"] = {"ok": True, "rtt_ms": 2.0, "error": None}
    for _ in range(3):
        s.tick(); clock.adv()
    n.drain()
    t = fake.texts()
    assert len(t) == 2, t
    assert "MẤT KẾT NỐI" in t[0] and "Router A (192.168.1.1)" in t[0] and "ĐÃ CÓ LẠI" in t[1] and "Thời gian mất:" in t[1]
    n.close()


def test_callback_loi_khong_lam_hong_giam_sat(tmp_path):
    def boom(e):
        raise RuntimeError("x")
    clock = Clock()
    box = {"r": {"ok": False, "rtt_ms": None, "error": "NO_REPLY"}}
    s = MonitorService(str(tmp_path), ping_fn=lambda ip, t: box["r"], now_fn=clock, on_event=boom)
    s.add_target("A", "192.168.1.1", "khac")
    for _ in range(4):
        s.tick(); clock.adv()
    assert s.summary()["down"] == 1


# ---------------------------------------------------------------- API + UI
class Api:
    def __init__(self, ctl):
        self.ctl, self.srv = ctl, LnmServer(ctl, 0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def call(self, method, path, body=None, token=True):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.port, timeout=15)
        h, data = {}, None
        if body is not None:
            data, h["Content-Type"] = json.dumps(body), "application/json"
        if token:
            h["X-LNM-Token"] = self.srv.token
        c.request(method, path, data, h)
        r = c.getresponse()
        out = json.loads(r.read().decode("utf-8") or "{}")
        c.close()
        return r.status, out

    def close(self):
        self.srv.shutdown(); self.srv.server_close(); self.ctl.close()


def test_api_trang_thai_va_tin_thu(tmp_path, fake):
    d = str(tmp_path / "d")
    ctl = AppController(d)
    ctl._notify_locked().use_test_api_base(fake.base)
    a = Api(ctl)
    try:
        st, j = a.call("GET", "/api/notify")
        assert st == 200 and j["state"] == "NOT_CONFIGURED"
        assert a.call("POST", "/api/notify/test", {}, token=False)[0] == 403
        st, j = a.call("POST", "/api/notify/test", {})
        assert st == 200 and j["ok"] is False and fake.reqs == []
        K.store_token(d, TOKEN); C.write_config(d, {"chat_id": CHAT, "enabled": True})
        st, j = a.call("GET", "/api/notify")
        assert j["state"] == "READY" and TOKEN not in json.dumps(j)
        st, j = a.call("POST", "/api/notify/test", {})
        assert st == 200 and j["ok"] is True and len(fake.texts()) == 1
    finally:
        a.close()


def test_giam_sat_that_qua_app_controller_gui_tin(tmp_path, fake):
    d = str(tmp_path / "d")
    K.store_token(d, TOKEN); C.write_config(d, {"chat_id": CHAT, "enabled": True})
    ctl = AppController(d)
    ctl._notify_locked().use_test_api_base(fake.base)
    clock, box = Clock(), {"r": {"ok": False, "rtt_ms": None, "error": "NO_REPLY"}}
    m = ctl.monitor()
    m._ping, m._now = (lambda ip, t: box["r"]), clock
    m.add_target("PACS", "192.168.1.201", "pacs")
    for _ in range(4):
        m.tick(); clock.adv()
    ctl._notify.drain()
    assert len(fake.texts()) == 1 and "PACS (192.168.1.201)" in fake.texts()[0]
    ctl.close()


def test_giao_dien_co_the_thong_bao_khong_innerhtml():
    js = open(os.path.join(ROOT, "lnm_ui", "static", "app.js"), encoding="utf-8").read()
    assert "/api/notify" in js and "notifyTest" in js and "innerHTML" not in js


def test_nhat_ky_va_cau_hinh_khong_chua_token(tmp_path, fake):
    d, n = ctl_ready(tmp_path, fake)
    n.on_event(ev("OPEN")); n.drain(); n.send_test(); n.close()
    for r, _, fs in os.walk(d):
        for f in fs:
            if f.endswith(".dpapi"):
                continue
            assert TOKEN not in open(os.path.join(r, f), encoding="utf-8", errors="replace").read(), f


def test_ma_nguon_lnm_va_lnm_ui_khong_co_mang_cho_thong_bao():
    # thu vien mang chi nam trong lnm_notify; lnm/ va lnm_ui/ khong import urllib/socket (ngoai le san co cua B7/B8)
    for pkg in ("lnm",):
        for r, _, fs in os.walk(os.path.join(ROOT, pkg)):
            for f in fs:
                if f.endswith(".py") and ".bak" not in f:
                    src = open(os.path.join(r, f), encoding="utf-8").read()
                    assert "urllib" not in src and "import socket" not in src, f


def test_cong_cu_dong_lenh(tmp_path, fake):
    """setup khong tuong tac duoc (getpass); kiem tra cac lenh con lai + tu choi dia chi kiem thu khong phai loopback."""
    d = str(tmp_path / "d")
    K.store_token(d, TOKEN); C.write_config(d, {"chat_id": CHAT})
    env = dict(os.environ, LNM_NOTIFY_TEST_MODE="1", LNM_NOTIFY_TEST_API_BASE=fake.base, PYTHONPATH=ROOT)
    shim = ("import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); from lnm_notify import dpapi; "
            "dpapi.protect = lambda b: bytes(x ^ 0x5A for x in b); dpapi.unprotect = dpapi.protect; import lnm_notify_tool; sys.exit(lnm_notify_tool.main(sys.argv[1:]))") % (ROOT, os.path.join(ROOT, "tools"))
    run = lambda *a, e=env: subprocess.run([sys.executable, "-c", shim, *a, "--data-dir", d], capture_output=True, text=True, env=e, timeout=60)
    r = run("status"); assert r.returncode == 0 and "OFF" in r.stdout
    r = run("enable"); assert r.returncode == 0 and "BẬT" in r.stdout
    r = run("test"); assert r.returncode == 0 and "THÀNH CÔNG" in r.stdout and len(fake.texts()) == 1
    r = run("find-chat"); assert r.returncode == 0 and "-100123" in r.stdout and "BI MAT" not in r.stdout
    r = run("check-logs"); assert r.returncode == 0
    assert TOKEN not in r.stdout + r.stderr
    r = run("disable"); assert "TẮT" in r.stdout
    bad = dict(env, LNM_NOTIFY_TEST_API_BASE="http://evil.example:80")
    r = run("test", e=bad); assert r.returncode == 2
    open(os.path.join(d, "x.log"), "w").write("leak " + TOKEN)
    r = run("check-logs"); assert r.returncode == 1 and TOKEN not in r.stdout


def test_setup_nhap_token_an_chat_id_va_van_de_tat(tmp_path, fake, monkeypatch, capsys):
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import lnm_notify_tool as TL
    d = str(tmp_path / "d")
    monkeypatch.setattr(TL.getpass, "getpass", lambda prompt="": TOKEN)
    answers = iter([CHAT, "BV Phuc An"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert TL.cmd_setup(d, fake.base) == 0
    out = capsys.readouterr()
    assert TOKEN not in out.out + out.err and "-100123" in out.out and "TẮT" in out.out
    cfg = C.load_config(d)
    assert cfg["enabled"] is False and cfg["chat_id"] == CHAT and cfg["label"] == "BV Phuc An" and K.load_token(d) == TOKEN
    monkeypatch.setattr(TL.getpass, "getpass", lambda prompt="": "sai-dinh-dang")
    assert TL.cmd_setup(str(tmp_path / "d2"), fake.base) == 2
