"""B8.5: den trang thai xanh nhay khi thiet bi dang hoat dong."""
import os
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = open(os.path.join(ROOT, "lnm_ui", "static", "app.js"), encoding="utf-8").read()
CSS = open(os.path.join(ROOT, "lnm_ui", "static", "style.css"), encoding="utf-8").read()


def test_den_co_trong_ma_nguon_va_ton_trong_giam_chuyen_dong():
    assert 'const led = ' in JS and 'led("on"' not in JS and 'led(r.on ? "on"' in JS and 'led(t.status === "UP" ? "on"' in JS
    assert ".led.on{" in CSS and "animation:ledblink" in CSS and "@keyframes ledblink" in CSS
    assert "prefers-reduced-motion:reduce){.led.on{animation:none}" in CSS
    assert "innerHTML" not in JS


def test_den_xanh_nhay_tren_man_giam_sat():
    pw = pytest.importorskip("playwright.sync_api")
    from datetime import datetime, timedelta, timezone
    from lnm_ui.app_core import AppController
    from lnm_ui.server import LnmServer
    import tempfile
    ctl = AppController(tempfile.mkdtemp(prefix="lnm_led_"))
    m = ctl.monitor()
    state = {"ok": True}
    m._ping = lambda ip, t: {"ok": state["ok"], "rtt_ms": 1.0 if state["ok"] else None, "error": None if state["ok"] else "NO_REPLY"}
    clock = [datetime(2026, 12, 19, 8, 0, 0, tzinfo=timezone(timedelta(hours=7)))]
    m._now = lambda: clock[0]
    m.add_target("May A", "192.168.1.50", "khac"); m.add_target("May B", "192.168.1.51", "khac")
    for _ in range(2):
        m.tick(); clock[0] += timedelta(seconds=10)
    srv = LnmServer(ctl, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with pw.sync_playwright() as p:
            b = p.chromium.launch()
            try:
                pg = b.new_page(viewport={"width": 1300, "height": 800}, reduced_motion="no-preference")
                pg.goto("http://127.0.0.1:%d/" % srv.port)
                pg.click("[data-screen=monitor]")
                pg.wait_for_selector(".led.on", timeout=8000)
                assert pg.locator(".led.on").count() == 2
                st = pg.eval_on_selector(".led.on", "e => { const c = getComputedStyle(e); return [c.animationName, c.backgroundColor]; }")
                assert st[0] == "ledblink" and st[1] == "rgb(34, 197, 94)"
                pg2 = b.new_page(reduced_motion="reduce")
                pg2.goto("http://127.0.0.1:%d/" % srv.port)
                pg2.click("[data-screen=monitor]")
                pg2.wait_for_selector(".led.on", timeout=8000)
                assert pg2.eval_on_selector(".led.on", "e => getComputedStyle(e).animationName") == "none"
            finally:
                b.close()
    finally:
        srv.shutdown(); srv.server_close(); ctl.close()


def test_den_tren_topology_co_du_lieu_va_chu_thich():
    views = open(os.path.join(ROOT, "lnm_ui", "views.py"), encoding="utf-8").read()
    assert '"discovery_status"' in views and '"activity_at"' in views
    assert 'class: "ledsvg "' in JS and "ledsvg.on" in CSS and "ledblinksvg" in CSS and "đang hoạt động (đáp ping" in JS
