"""B6 - ra soat an toan web cuc bo (bang chung rieng cho tung lop bao ve; khong sua ma nguon)."""
import glob
import json
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_ui import Client, mkctl, ROOT  # noqa: E402

TRAVERSAL = ["../x", "a/../../x", "..", "/etc/passwd", "a\\b", "a/\x00b", "", None, 5]


@pytest.fixture
def cl(tmp_path):
    c = Client(mkctl(tmp_path))
    yield c
    c.close()


def _export(cl):
    cl.post("/api/profile", {"profile": "single"})
    sid = cl.get("/api/subnets")[1]["subnets"][0]["subnet_id"]
    cl.run([sid])
    st, j = cl.post("/api/export", {"scope": "subnet", "subnet_id": sid, "format": "csv"})
    assert st == 200, j
    return j


def test_bind_chi_loopback(cl):
    assert cl.srv.server_address[0] == "127.0.0.1"


def test_host_la_va_origin_khac(cl):
    for h in ("evil.example", "127.0.0.1", "127.0.0.1:1", "localhost.evil.com"):
        assert cl.req("/api/state", host=h)[0] == 403, h
    st, b, hd = cl.req("/api/state", headers={"Origin": "http://evil.example"})
    assert not any(k.lower().startswith("access-control-") for k in hd)       # khong mo CORS
    st, b, hd = cl.req("/api/profile", body={"profile": "single"}, token=False, headers={"Origin": "http://evil.example"})
    assert st == 403


def test_csrf_moi_post_doi_trang_thai_can_token(cl):
    for p, body in [("/api/profile", {"profile": "single"}), ("/api/subnets", {"cidr": "10.1.2.0/24"}), ("/api/subnets/exclusions", {}),
                    ("/api/run", {"subnet_ids": []}), ("/api/export", {}), ("/api/shutdown", {})]:
        assert cl.req(p, body=body, token=False)[0] == 403, p
        assert cl.req(p, body=body, token=False, headers={"X-LNM-Token": "sai"})[0] == 403, p
    assert cl.srv.ctl.subnets() is not None


def test_form_post_khong_token_bi_chan(cl):
    st, b, h = cl.req("/api/profile", raw=b"profile=single", token=False, headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert st == 403


# --- U05/U06: bang chung rieng tung lop ---
@pytest.mark.parametrize("rel", TRAVERSAL)
def test_lop1_chuoi_hop_le_tu_chan_khi_lop2_bi_vo_hieu(cl, monkeypatch, rel):
    """Lop 1 (kiem tra chuoi): van chan du commonpath bi ep luon 'hop le'."""
    _export(cl)
    monkeypatch.setattr(os.path, "commonpath", lambda paths: cl.ctl.reports_dir)
    with pytest.raises(Exception) as e:
        cl.ctl.report_path(rel)
    assert getattr(e.value, "status", None) in (400, 404)
    assert getattr(e.value, "code", None) in ("BAD_PATH", "NOT_FOUND")
    if rel in ("../x", "a/../../x", "..", "/etc/passwd", "a\\b", "a/\x00b", "", None, 5):
        assert e.value.code == "BAD_PATH"


def test_lop2_commonpath_chan_thoat_ra_ngoai_ma_lop1_khong_thay(cl):
    """Lop 2 (commonpath): bieu thuc dung nguyen van, kiem tren duong dan da abspath thoat khoi reports_dir
    (ke ca thu muc anh em trung tien to 'reports_evil' ma startswith se bo lot)."""
    rd = cl.ctl.reports_dir
    outside = [os.path.abspath(os.path.join(rd, "..", "x")), rd + "_evil/x", os.path.dirname(rd)]
    for p in outside:
        assert os.path.commonpath([p, rd]) != rd, p
    assert os.path.commonpath([os.path.join(rd, "export-1", "a.csv"), rd]) == rd


def test_lop2_hoat_dong_khi_lop1_bi_vo_hieu(cl, monkeypatch):
    """Vo hieu lop 1 bang cach thay split: '..' khong con bi bat -> lop 2 + isfile van chan (404)."""
    _export(cl)
    rd = cl.ctl.reports_dir
    open(os.path.join(os.path.dirname(rd), "secret_out.txt"), "w").write("x")
    import lnm_ui.app_core as AC

    real = AC.AppController.report_path
    src = open(AC.__file__, encoding="utf-8").read()
    assert 'or ".." in rel.split("/")' in src
    ns = {}
    code = src.replace('or ".." in rel.split("/")', "")
    ns["__file__"] = AC.__file__
    exec(compile(code, "mut_app_core", "exec"), ns)       # ban sao cuc bo trong bo nho cua test; khong ghi tep
    ctl = ns["AppController"].__new__(ns["AppController"])
    ctl.reports_dir = rd
    for rel in ("../secret_out.txt", "a/../../secret_out.txt"):
        with pytest.raises(ns["UiError"]) as e:
            ns["AppController"].report_path(ctl, rel)
        assert e.value.status == 404
    assert real  # ma that khong bi sua


@pytest.mark.parametrize("p", ["../d/store/ui_runlog.json", "%2e%2e/x", "..%2fx", "export-x/../../../etc/passwd", "/etc/passwd", "C:/Windows/win.ini"])
def test_tai_ve_qua_http_khong_thoat(cl, p):
    _export(cl)
    st, b, h = cl.req("/api/download?path=" + p)
    assert st in (400, 404) and b"root:" not in b and b"[fonts]" not in b


def test_tai_ve_hop_le_chi_trong_reports(cl):
    j = _export(cl)
    f = (j.get("files") or j.get("paths") or [None])[0]
    assert f is not None, j
    import urllib.parse
    st, b, h = cl.req("/api/download?path=" + urllib.parse.quote(f if isinstance(f, str) else f["path"]))
    assert st == 200


def test_khong_endpoint_thuc_thi_lenh():
    src = open(os.path.join(ROOT, "lnm_ui", "server.py"), encoding="utf-8").read()
    routes = set(re.findall(r'"(/api/[a-z/]+)"', src))
    assert not any(w in r for r in routes for w in ("exec", "cmd", "shell", "command", "eval", "system", "ping", "scan"))
    for f in glob.glob(os.path.join(ROOT, "lnm_ui", "*.py")):
        if os.path.basename(f) in ("lanview.py", "speed.py", "pinger.py"):      # B7.8: ngoai le, rang buoc rieng o test_lanview.py; B8.2: pinger.py, rang buoc rieng o test_b8_monitor.py
            continue
        t = open(f, encoding="utf-8").read()
        if os.path.basename(f) == "server.py":      # B7: ngoai le hep da ghi nhan (SO_EXCLUSIVEADDRUSE tren Windows), xem test_ui
            from test_ui import _strip_b7_socket_exception
            t = _strip_b7_socket_exception(t)
        for bad in ("subprocess", "os.system", "os.popen", "eval(", "exec(", "__import__", "pickle", "socket", "urllib.request"):
            assert bad not in t, (f, bad)


def test_khong_ro_ri_bi_mat_trong_log_va_loi(cl):
    secret = "hunter2SECRETvalue"
    for raw in (('{"password":"%s","x":' % secret).encode(), ('{"profile":"%s"}' % ("password=" + secret)).encode()):
        st, b, h = cl.req("/api/profile", raw=raw)
        assert secret.encode() not in b
    st, b, h = cl.req("/api/download?path=password%3D" + secret)
    assert secret.encode() not in b
    logs = ""
    for f in glob.glob(os.path.join(cl.ctl.data_dir, "logs", "*")):
        logs += open(f, encoding="utf-8", errors="replace").read()
    assert secret not in logs
    st, b, h = cl.req("/api/nope")
    assert b"Traceback" not in b and b"File \"" not in b


def test_nhat_ky_http_khong_ghi_chuoi_truy_van(cl):
    cl.req("/api/download?path=token%3Dabc123XYZ")
    logs = ""
    for f in glob.glob(os.path.join(cl.ctl.data_dir, "logs", "*")):
        logs += open(f, encoding="utf-8", errors="replace").read()
    assert "abc123XYZ" not in logs and "/api/download?<an>" in logs
