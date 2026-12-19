"""B7.3 - nhanh TU CHOI POST (403 BAD_HOST/BAD_TOKEN, 413) phai: dong ket noi co kiem soat, doc-vut than yeu cau CO GIOI HAN (kich thuoc + thoi gian),
khong doc vo han, chong Content-Length bat thuong; POST hop le co han muc thoi gian nhan than (408). GET khong doi.
Nguyen nhan goc (B7.2, Windows that): may chu tra 403 va dong truoc khi than toi -> Windows loai bo phan hoi da nhan (WinError 10053).
Tren Linux khong tai hien duoc mat phan hoi, nen test do hanh vi may chu: NHAN BIET may chu da cho/doc than truoc khi dong (truoc B7.3: dong sau ~2 ms)."""
import os
import socket
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_ui import Client, mkctl  # noqa: E402
import lnm_ui.server as S  # noqa: E402


class Probe:
    """Client + may chu co do: ghi thoi diem may chu dong socket va so byte con chua doc luc dong."""
    def __init__(self, ctl):
        self.close_times = {}
        self.ports = {}
        self.unread = {}
        probe = self

        class SP(S.LnmServer):
            def get_request(self):
                conn, addr = super().get_request()
                probe.ports[id(conn)] = addr[1]              # luu cong nguon luc nhan ket noi (getpeername co the loi sau khi hai chieu da dong)
                return conn, addr

            def shutdown_request(self, request):
                try:
                    p = probe.ports.get(id(request))
                    request.setblocking(False)
                    try:
                        u = len(request.recv(1 << 20, socket.MSG_PEEK))
                    except OSError:
                        u = 0
                    probe.close_times[p] = time.perf_counter()
                    probe.unread[p] = u
                except OSError:
                    pass
                super().shutdown_request(request)

        self.srv = SP(ctl, 0)
        self.ctl = ctl
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()
        self.port = self.srv.port
        self.token = self.srv.token

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.ctl.close()


@pytest.fixture
def pr(tmp_path):
    p = Probe(mkctl(tmp_path))
    yield p
    p.close()


def _hdr(pr, body_len=None, token=False, extra=(), path="/api/shutdown", method="POST"):
    h = ["%s %s HTTP/1.1" % (method, path), "Host: 127.0.0.1:%d" % pr.port, "Content-Type: application/json"]
    if token:
        h.append("X-LNM-Token: " + pr.token)
    if body_len is not None:
        h.append("Content-Length: %d" % body_len)
    h.extend(extra)
    return ("\r\n".join(h) + "\r\n\r\n").encode("ascii")


def _conn(pr):
    s = socket.create_connection(("127.0.0.1", pr.port), timeout=10)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return s


def _read_all(s, limit_s=8.0):
    """Doc toi EOF; tra (bytes, thoi_gian_toi_EOF, ket_thuc)."""
    t0 = time.perf_counter()
    s.settimeout(limit_s)
    buf = b""
    try:
        while True:
            d = s.recv(65536)
            if not d:
                return buf, time.perf_counter() - t0, "EOF"
            buf += d
    except socket.timeout:
        return buf, time.perf_counter() - t0, "TIMEOUT"
    except OSError:
        return buf, time.perf_counter() - t0, "ERR"


def _status(b):
    return int(b.split(b" ", 2)[1]) if b.startswith(b"HTTP/") else None


def _hdrs(b):
    head = b.split(b"\r\n\r\n", 1)[0].decode("iso-8859-1").split("\r\n")[1:]
    return {k.strip().lower(): v.strip() for k, v in (l.split(":", 1) for l in head if ":" in l)}


# ----------------------------------------------------------------- hanh vi cot loi (truoc B7.3: FAIL)
def test_tu_choi_403_khi_than_toi_cham_may_chu_cho_va_doc_than_truoc_khi_dong(pr):
    s = _conn(pr)
    lport = s.getsockname()[1]
    s.sendall(_hdr(pr, 2))
    t_body = time.perf_counter() + 0.4
    time.sleep(0.4)
    s.sendall(b"{}")                                    # than toi SAU khi may chu da tra loi
    data, dt, end = _read_all(s)
    assert _status(data) == 403 and end == "EOF"
    t0 = time.time()
    while lport not in pr.close_times and time.time() - t0 < 3:
        time.sleep(0.01)
    assert pr.close_times[lport] >= t_body, "may chu dong truoc khi than toi (nguyen nhan 10053 tren Windows)"
    assert pr.unread[lport] == 0
    s.close()


def test_tu_choi_403_than_gui_lam_hai_lan_lien_tiep_khong_con_byte_chua_doc(pr):
    for _ in range(30):
        s = _conn(pr)
        lport = s.getsockname()[1]
        s.sendall(_hdr(pr, 2))
        s.sendall(b"{}")
        data, dt, end = _read_all(s)
        assert _status(data) == 403 and end == "EOF"
        s.close()
        t0 = time.time()
        while lport not in pr.unread and time.time() - t0 < 3:      # may chu dong socket SAU khi may khach da thay EOF
            time.sleep(0.01)
        assert pr.unread[lport] == 0


def test_phan_hoi_tu_choi_co_Connection_close(pr):
    s = _conn(pr)
    s.sendall(_hdr(pr, 2) + b"{}")
    data, _, _ = _read_all(s)
    assert _hdrs(data).get("connection", "").lower() == "close"
    s.close()


# ----------------------------------------------------------------- gioi han kich thuoc
def test_than_vuot_gioi_han_khong_token_chi_doc_toi_da_DRAIN_MAX(pr, monkeypatch):
    monkeypatch.setattr(S, "DRAIN_MAX", 5000, raising=False)
    monkeypatch.setattr(S, "DRAIN_TIMEOUT", 1.0, raising=False)
    counts = []
    orig = S.Handler._drain_body if hasattr(S.Handler, "_drain_body") else None
    assert orig is not None, "thieu Handler._drain_body"

    def spy(self):
        n = orig(self)
        counts.append(n)
        return n
    monkeypatch.setattr(S.Handler, "_drain_body", spy)
    s = _conn(pr)
    s.sendall(_hdr(pr, 1000000))
    try:
        s.sendall(b"a" * 300000)
    except OSError:
        pass
    data, dt, end = _read_all(s)
    assert _status(data) == 403
    assert dt < 4.0
    time.sleep(0.2)
    assert counts and counts[0] <= 5000
    s.close()


def test_413_co_token_than_vuot_MAX_BODY_tra_413_close_va_bi_chan(pr, monkeypatch):
    monkeypatch.setattr(S, "DRAIN_TIMEOUT", 1.0, raising=False)
    s = _conn(pr)
    s.sendall(_hdr(pr, S.MAX_BODY + 1, token=True))
    try:
        s.sendall(b"a" * (S.MAX_BODY + 1))
    except OSError:
        pass
    data, dt, end = _read_all(s)
    assert _status(data) == 413
    assert _hdrs(data).get("connection", "").lower() == "close"
    assert dt < 4.0
    s.close()


# ----------------------------------------------------------------- gioi han thoi gian
def test_tu_choi_khai_bao_than_nhung_khong_gui_dong_trong_DRAIN_TIMEOUT(pr, monkeypatch):
    monkeypatch.setattr(S, "DRAIN_TIMEOUT", 0.6, raising=False)
    s = _conn(pr)
    s.sendall(_hdr(pr, 1000))                           # khai bao 1000 byte, khong gui
    data, dt, end = _read_all(s, 6.0)
    assert _status(data) == 403
    assert end == "EOF" and dt < 3.0, (end, dt)         # khong treo vo han
    s.close()


def test_than_nhan_cham_tung_byte_van_bi_cat_boi_han_muc_TONG(pr, monkeypatch):
    monkeypatch.setattr(S, "DRAIN_TIMEOUT", 0.8, raising=False)
    s = _conn(pr)
    s.sendall(_hdr(pr, 1000))
    stop = time.perf_counter() + 5.0
    t0 = time.perf_counter()
    closed = False
    try:
        while time.perf_counter() < stop:
            s.sendall(b"x")
            time.sleep(0.1)
    except OSError:
        closed = True
    assert closed and time.perf_counter() - t0 < 4.0     # slowloris: khong giu ket noi qua han muc tong
    s.close()


def test_POST_hop_le_than_khong_toi_tra_408_va_dong(pr, monkeypatch):
    monkeypatch.setattr(S, "BODY_TIMEOUT", 0.6, raising=False)
    s = _conn(pr)
    s.sendall(_hdr(pr, 50, token=True, path="/api/profile"))     # khai bao 50 byte, khong gui
    data, dt, end = _read_all(s, 6.0)
    assert _status(data) == 408 and end == "EOF" and dt < 3.0, (data[:60], end, dt)
    s.close()


# ----------------------------------------------------------------- Content-Length bat thuong: khong doc, dong ngay
@pytest.mark.parametrize("extra", [("Content-Length: 5",), ("Content-Length: -1",), ("Content-Length: abc",), ("Transfer-Encoding: chunked",)])
def test_Content_Length_bat_thuong_khong_doc_than_va_dong_ngay(pr, monkeypatch, extra):
    monkeypatch.setattr(S, "DRAIN_TIMEOUT", 3.0, raising=False)
    s = _conn(pr)
    s.sendall(_hdr(pr, 2, extra=extra) if not extra[0].startswith("Content-Length: -") and not extra[0].startswith("Content-Length: abc") else _hdr(pr, None, extra=extra))
    data, dt, end = _read_all(s, 6.0)
    assert _status(data) in (400, 403) and end == "EOF" and dt < 1.5, (data[:60], end, dt)   # khong cho than
    s.close()


# ----------------------------------------------------------------- luong hop le va GET khong doi
def test_POST_binh_thuong_co_token_van_hoat_dong_va_shutdown_van_dat_co(pr):
    s = _conn(pr)
    s.sendall(_hdr(pr, 2, token=True) + b"{}")
    data, _, _ = _read_all(s)
    assert _status(data) == 200
    assert pr.srv.shutdown_requested.is_set()
    s.close()


def test_POST_co_token_than_JSON_hop_le_gui_hai_lan_van_xu_ly_dung(pr):
    body = b'{"profile": "DEMO_FIXTURE"}'
    s = _conn(pr)
    s.sendall(_hdr(pr, len(body), token=True, path="/api/profile"))
    time.sleep(0.2)
    s.sendall(body)
    data, _, _ = _read_all(s)
    assert _status(data) in (200, 400)               # xu ly binh thuong, khong 408/403
    s.close()


@pytest.mark.parametrize("path,ok", [("/api/state", (200,)), ("/api/download?path=export-x/../../../etc/passwd", (400, 404)),
                                      ("/api/download?path=../../etc/hosts", (400, 404)), ("/api/download?path=export-x/../../../zzz/qqq", (400, 404))])
def test_GET_khong_doi_hanh_vi(pr, path, ok):
    s = _conn(pr)
    s.sendall(_hdr(pr, None, path=path, method="GET"))
    data, _, end = _read_all(s)
    assert _status(data) in ok and end == "EOF"
    assert b"root:" not in data
    s.close()


# ----------------------------------------------------------------- tai nguyen
def test_giai_phong_thread_va_socket_sau_nhieu_lan_tu_choi_cham(pr, monkeypatch):
    monkeypatch.setattr(S, "DRAIN_TIMEOUT", 0.5, raising=False)
    base = threading.active_count()
    conns = []
    for _ in range(40):
        s = _conn(pr)
        s.sendall(_hdr(pr, 100))
        conns.append(s)
    for s in conns:
        _read_all(s, 6.0)
        s.close()
    t0 = time.time()
    while threading.active_count() > base and time.time() - t0 < 5:
        time.sleep(0.1)
    assert threading.active_count() <= base + 1
