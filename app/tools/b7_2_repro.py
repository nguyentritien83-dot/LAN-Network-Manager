"""B7.2 - PHEP THU TAI HIEN (chi do, KHONG sua ma ung dung): POST /api/shutdown khong token bi ngat ket noi (WinError 10053/10054)?

May chu: chay NGAY TRONG tien trinh nay bang lop that lnm_ui.server.LnmServer (khong sua), chi gan them lop con Handler de GHI thoi gian
(thoi diem ghi xong phan hoi, thoi diem dong socket, so byte request con chua doc). Du lieu o thu muc tam, che do Demo/Fixture, chi 127.0.0.1.
May khach: socket tho de kiem soat: so byte gui, so byte doc, dong trang thai, header, ngoai le + ma loi, thoi diem.
Dung:  python tools/b7_2_repro.py [--n 200] [--out repro.json] [--stress]
Moi truong khong lam gi ngoai localhost. Chi thu vien chuan.
"""
import argparse
import errno
import json
import os
import platform
import shutil
import socket
import sys
import tempfile
import threading
import time

def _find_root():
    """Thu muc goc ung dung (co lnm_ui): bien LNM_ROOT, hoac cha cua tools/, hoac ban giai nen moi nhat cua pilot B7.1 (de chay duoc tu bat ky dau)."""
    import glob
    cands = [os.environ.get("LNM_ROOT") or "", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
    up = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    hits = []
    for pat in ("LNM_B7_3_Pilot", "LNM_B7_1_Pilot", "LNM_B7_Pilot"):
        hits += glob.glob(os.path.join(up, pat, "run_*", "work", "**", "run_lnm.bat"), recursive=True)
    cands += [os.path.dirname(h) for h in sorted(hits, key=os.path.getmtime, reverse=True)]      # ban giai nen MOI NHAT truoc (B7.3 neu co)
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "lnm_ui", "server.py")):
            return c
    sys.exit("Khong tim thay thu muc ung dung (lnm_ui). Dat bien LNM_ROOT hoac chep tep nay vao thu muc tools cua ung dung.")


ROOT = _find_root()
sys.path.insert(0, ROOT)
from lnm_ui.app_core import AppController                      # noqa: E402
from lnm_ui.server import LnmServer, Handler, MAX_BODY         # noqa: E402

BODY = b"{}"
BIG = b'{"x":"' + b"a" * 20000 + b'"}'          # < MAX_BODY (65536)
BIG60 = b'{"x":"' + b"a" * 60000 + b'"}'
HUGE = b'{"x":"' + b"a" * 1000000 + b'"}'        # > MAX_BODY: may chu khong co token khong kiem kich thuoc truoc khi tu choi


class _Tee:
    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8")
        self.o = sys.__stdout__

    def write(self, t):
        self.o.write(t)
        self.f.write(t)

    def flush(self):
        self.o.flush()
        self.f.flush()


def _antivirus():
    """Chi doc danh sach AV da dang ky (Windows). Khong du quyen/khong co -> NOT AVAILABLE. Khong tim cach vuot quyen."""
    if os.name != "nt":
        return "NOT AVAILABLE (khong phai Windows)"
    import subprocess
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                            "Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct | Select-Object -ExpandProperty displayName"],
                           capture_output=True, text=True, timeout=30)
        names = [x.strip() for x in r.stdout.splitlines() if x.strip()]
        return names if (r.returncode == 0 and names) else "NOT AVAILABLE (rc=%s)" % r.returncode
    except Exception as e:                                   # noqa: BLE001
        return "NOT AVAILABLE (%s)" % type(e).__name__


class Rec:
    """Ghi nhan phia may chu theo tung ket noi (khoa = cong nguon cua may khach)."""
    def __init__(self):
        self.lock = threading.Lock()
        self.d = {}

    def set(self, port, **kw):
        with self.lock:
            self.d.setdefault(port, {}).update(kw)

    def get(self, port):
        with self.lock:
            return dict(self.d.get(port, {}))


REC = Rec()
PORTS = {}


class H2(Handler):
    def _send(self, status, body, ctype, extra=None):
        super()._send(status, body, ctype, extra)
        REC.set(self.client_address[1], t_resp_written=time.perf_counter(), status_sent=status)


class S2(LnmServer):
    def handle_error(self, request, client_address):
        et = sys.exc_info()[0]
        k = "%s/%s" % (et.__name__ if et else "?", getattr(sys.exc_info()[1], "winerror", None) or getattr(sys.exc_info()[1], "errno", None))
        SRV_EXC[k] = SRV_EXC.get(k, 0) + 1         # ghi dem ngoai le phia may chu (vd. reset khi doc dong yeu cau)

    def get_request(self):
        conn, addr = super().get_request()
        PORTS[id(conn)] = addr[1]                     # getpeername co the loi khi hai chieu da dong -> luu cong nguon luc nhan ket noi
        return conn, addr

    def shutdown_request(self, request):
        port = None
        try:
            port = PORTS.get(id(request)) or request.getpeername()[1]
            request.setblocking(False)
            try:
                unread = len(request.recv(1 << 20, socket.MSG_PEEK))
            except (BlockingIOError, OSError):
                unread = 0
            REC.set(port, t_server_close=time.perf_counter(), server_unread_bytes=unread)
        except OSError:
            pass
        super().shutdown_request(request)


def get_bytes(path):
    return ("GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nAccept-Encoding: identity\r\n\r\n" % (path, PORT[0])).encode("ascii")


def request_bytes(path, body, token=None, http11=False, with_cl=True):
    h = ["POST %s HTTP/1.%d" % (path, 1 if http11 else 1), "Host: 127.0.0.1:%d" % PORT[0], "Content-Type: application/json"]
    if token:
        h.append("X-LNM-Token: " + token)
    if with_cl:
        h.append("Content-Length: %d" % len(body))
    if http11 is False:
        pass
    return ("\r\n".join(h) + "\r\n\r\n").encode("ascii")


PORT = [0]


def one(port, token, case):
    """Chay 1 phep thu; tra ve dict ket qua phia may khach (+ so lieu may chu)."""
    t0 = time.perf_counter()
    r = {"case": case["id"], "sent": 0, "read": 0, "status": None, "conn_hdr": None, "exc": None, "winerr": None, "end": None}
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(5)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    try:
        s.connect(("127.0.0.1", port))
        lport = s.getsockname()[1]
        if case.get("get"):
            hdr = get_bytes(case["get"])
            body = b""
        else:
            hdr = request_bytes("/api/shutdown", case["body"], token if case["token"] else None, with_cl=case["cl"])
            body = case["body"]
        mode = case["send"]
        try:
            if mode == "together":                       # nhu urllib: tieu de + than trong 1 lan gui
                s.sendall(hdr + body)
                r["sent"] = len(hdr) + len(body)
            elif mode == "split_delay":                  # tieu de truoc, than sau case["delay"] giay (may khach cham)
                s.sendall(hdr)
                r["sent"] = len(hdr)
                time.sleep(case["delay"])
                s.sendall(body)
                r["sent"] += len(body)
            elif mode == "header_only":                  # khong co than
                s.sendall(hdr)
                r["sent"] = len(hdr)
            elif mode == "read_then_body":               # doc phan hoi truoc khi gui than (than khong bao gio gui) - doi chung
                s.sendall(hdr)
                r["sent"] = len(hdr)
        except OSError as e:
            r["exc"] = "%s(send)" % type(e).__name__
            r["winerr"] = getattr(e, "winerror", None) or e.errno
        if case.get("read_delay"):
            time.sleep(case["read_delay"])
        buf = b""
        try:
            while True:
                d = s.recv(65536)
                if not d:
                    r["end"] = "EOF"
                    break
                if r["read"] == 0:
                    r["t_first_byte_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                r["read"] += len(d)
                buf += d
        except socket.timeout:
            r["end"] = "TIMEOUT"
        except OSError as e:
            r["end"] = "ERR"
            r["exc"] = (r["exc"] or "") + type(e).__name__
            r["winerr"] = getattr(e, "winerror", None) or e.errno
        r["t_end_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        if buf:
            head, _, rest = buf.partition(b"\r\n\r\n")
            lines = head.decode("iso-8859-1").split("\r\n")
            r["status"] = int(lines[0].split()[1]) if len(lines[0].split()) > 1 else None
            hd = {k.strip().lower(): v.strip() for k, v in (l.split(":", 1) for l in lines[1:] if ":" in l)}
            r["conn_hdr"] = hd.get("connection")
            r["resp_headers"] = sorted(hd)
            cl = int(hd.get("content-length", "-1"))
            r["resp_complete"] = cl >= 0 and len(rest) >= cl
        s.close()
        time.sleep(0.02)
        r["srv"] = {k: (round((v - t0) * 1000, 2) if k.startswith("t_") else v) for k, v in REC.get(lport).items()}
    except OSError as e:
        r["exc"] = "%s(connect)" % type(e).__name__
        r["end"] = "CONNECT_FAIL"
    return r


def verdict(r):
    if r["status"] is None:
        return "NO_RESPONSE"           # khong doc duoc dong trang thai: loi that su (nhu 10053 truoc khi nhan)
    if r["end"] in ("ERR",) and r.get("resp_complete"):
        return "RESPONSE_THEN_RESET"
    if r["end"] == "ERR":
        return "PARTIAL_THEN_RESET"
    return "OK"


CASES = [
    {"id": "1_no_token_no_body", "token": False, "body": b"", "cl": False, "send": "header_only"},
    {"id": "1b_no_token_CL0", "token": False, "body": b"", "cl": True, "send": "together"},
    {"id": "2_no_token_body_together(urllib)", "token": False, "body": BODY, "cl": True, "send": "together"},
    {"id": "2b_no_token_body20KB_together", "token": False, "body": BIG, "cl": True, "send": "together"},
    {"id": "2c_no_token_body60KB_together", "token": False, "body": BIG60, "cl": True, "send": "together"},
    {"id": "2d_no_token_body1MB_together", "token": False, "body": HUGE, "cl": True, "send": "together"},
    {"id": "3z_no_token_body_2sends_nodelay0", "token": False, "body": BODY, "cl": True, "send": "split_delay", "delay": 0},
    {"id": "3a_no_token_body_slow0.05s", "token": False, "body": BODY, "cl": True, "send": "split_delay", "delay": 0.05},
    {"id": "3b_no_token_body_slow0.5s", "token": False, "body": BODY, "cl": True, "send": "split_delay", "delay": 0.5},
    {"id": "4_no_token_body_full_then_read_late", "token": False, "body": BODY, "cl": True, "send": "together", "read_delay": 0.3},
    {"id": "5_TOKEN_control_body", "token": True, "body": BODY, "cl": True, "send": "together"},
    {"id": "5b_TOKEN_control_noBody", "token": True, "body": b"", "cl": False, "send": "header_only"},
]


def _g(i, path):
    return {"id": "G%s_GET %s" % (i, path), "get": path, "token": False, "body": b"", "cl": False, "send": "header_only"}


GET_CASES = [
    _g("0", "/api/state"),                                               # doi chung hop le
    _g("1", "/api/download?path=export-x/../../../etc/passwd"),          # = test that bai (b6_security_review)
    _g("2", "/api/download?path=../../etc/passwd"),                      # = test that bai (test_ui)
    _g("3", "/api/download?path=..%2f..%2f..%2fetc%2fpasswd"),
    _g("4", "/api/download?path=export-x/../../../zzz/qqq"),             # doi chung: cung cau truc, khong co 'etc/passwd'
    _g("5", "/api/download?path=../../etc/hosts"),
    _g("6", "/api/download?path=/etc/passwd"),
    _g("7", "/api/download?path=C:/Windows/win.ini"),
]


def urllib_sequence(port, token, n):
    """Mo phong dung test: POST co token roi POST khong token (urllib), dem so lan loi ket noi."""
    import urllib.request, urllib.error
    bad = 0
    codes = {}
    for _ in range(n):
        for tok in (True, False):
            h = {"Content-Type": "application/json"}
            if tok:
                h["X-LNM-Token"] = token
            rq = urllib.request.Request("http://127.0.0.1:%d/api/shutdown" % port, data=b"{}", headers=h)
            try:
                with urllib.request.urlopen(rq, timeout=20) as resp:
                    codes[resp.status] = codes.get(resp.status, 0) + 1
            except urllib.error.HTTPError as e:
                e.read()
                codes[e.code] = codes.get(e.code, 0) + 1
            except OSError as e:
                bad += 1
                k = "ERR_%s" % (getattr(e, "winerror", None) or getattr(e, "errno", None) or type(e).__name__)
                codes[k] = codes.get(k, 0) + 1
    return {"pairs": n, "client_connection_errors": bad, "codes": codes}


def urllib_get(port, n):
    """GET bang urllib (dung cach cua test that) cho cac duong dan co 'etc/passwd' va doi chung; dem loi ket noi."""
    import urllib.request, urllib.error
    res = {}
    for pth in ("export-x/../../../etc/passwd", "../../etc/passwd", "export-x/../../../zzz/qqq"):
        codes = {}
        for _ in range(n):
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/api/download?path=%s" % (port, pth), timeout=20) as resp:
                    k = str(resp.status)
            except urllib.error.HTTPError as e:
                e.read()
                k = str(e.code)
            except OSError as e:
                k = "ERR_%s" % (getattr(e, "winerror", None) or getattr(e, "errno", None) or type(e).__name__)
            codes[k] = codes.get(k, 0) + 1
        res[pth] = codes
    return res


SRV_EXC = {}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200, help="so lan lap moi truong hop")
    ap.add_argument("--out", default=None, help="tep JSON; mac dinh: <thu muc nguoi dung>/LNM_B7_2_Repro/<thoi gian>/results.json")
    ap.add_argument("--stress", action="store_true", help="them tai CPU nen (gay canh tranh thoi gian)")
    a = ap.parse_args(argv)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    if a.out is None:
        d = os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), "LNM_B7_2_Repro", stamp)
        os.makedirs(d, exist_ok=True)
        a.out = os.path.join(d, "results_py%d.%d.json" % sys.version_info[:2])
    logpath = os.path.splitext(a.out)[0] + "_console.txt"
    me = os.path.abspath(__file__)
    import hashlib
    sha = hashlib.sha256(open(me, "rb").read()).hexdigest()
    tee = _Tee(logpath)
    sys.stdout = tee
    print("b7_2_repro.py sha256=%s" % sha)
    print("Lenh: %s" % " ".join(sys.argv))
    avinfo = _antivirus()
    print("Phan mem diet virus dang ky (chi doc): %s" % avinfo)
    tmp = tempfile.mkdtemp(prefix="b7_2_")
    ctl = AppController(os.path.join(tmp, "d"), fixture_dir=os.path.join(ROOT, "fixtures"))
    srv = S2(ctl, 0)
    srv.RequestHandlerClass = H2
    PORT[0] = srv.port
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    stop = threading.Event()
    if a.stress:
        def burn():
            while not stop.is_set():
                sum(i * i for i in range(20000))
        for _ in range(max(2, (os.cpu_count() or 2))):
            threading.Thread(target=burn, daemon=True).start()
    out = {"script_sha256": sha, "argv": sys.argv, "antivirus_registered": avinfo, "python": sys.version.split()[0], "platform": platform.platform(), "n": a.n, "stress": a.stress, "http_protocol_version": Handler.protocol_version,
           "max_body": MAX_BODY, "cases": {}, "samples": {}}
    for c in CASES:
        reps = min(a.n, 20) if (c.get("delay") or c.get("read_delay")) and c.get("delay") != 0 else a.n        # cac phep co cho cham lap it hon
        res = [one(srv.port, srv.token, c) for _ in range(reps)]
        out.setdefault("reps", {})[c["id"]] = reps
        agg = {}
        for r in res:
            v = verdict(r)
            agg[v] = agg.get(v, 0) + 1
        errs = {}
        for r in res:
            if r["exc"]:
                k = "%s/%s" % (r["exc"], r["winerr"])
                errs[k] = errs.get(k, 0) + 1
        out["cases"][c["id"]] = {"verdicts": agg, "errors": errs,
                                  "status_counts": {str(k): sum(1 for r in res if r["status"] == k) for k in {r["status"] for r in res}},
                                  "connection_header": sorted({str(r["conn_hdr"]) for r in res}),
                                  "server_unread_bytes_at_close": sorted({r.get("srv", {}).get("server_unread_bytes") for r in res if r.get("srv")} , key=lambda x: (x is None, x))}
        out["samples"][c["id"]] = res[0]
    for c in GET_CASES:
        reps = min(a.n, 100)
        res = [one(srv.port, srv.token, c) for _ in range(reps)]
        agg = {}
        for r in res:
            v = verdict(r)
            agg[v] = agg.get(v, 0) + 1
        errs = {}
        for r in res:
            if r["exc"]:
                k = "%s/%s" % (r["exc"], r["winerr"])
                errs[k] = errs.get(k, 0) + 1
        out.setdefault("reps", {})[c["id"]] = reps
        out["cases"][c["id"]] = {"verdicts": agg, "errors": errs,
                                  "status_counts": {str(k): sum(1 for r in res if r["status"] == k) for k in {r["status"] for r in res}},
                                  "connection_header": sorted({str(r["conn_hdr"]) for r in res}), "server_unread_bytes_at_close": None}
        out["samples"][c["id"]] = res[0]
    out["urllib_sequence_like_test"] = urllib_sequence(srv.port, srv.token, a.n)
    out["urllib_get_traversal_like_tests"] = urllib_get(srv.port, min(a.n, 100))
    out["server_side_exceptions"] = SRV_EXC
    stop.set()
    # trang thai sau shutdown: cong con phuc vu (test khong dung server) -> dong that roi kiem tra bind
    srv.shutdown()
    srv.server_close()
    ctl.close()
    time.sleep(0.2)
    chk = socket.socket()
    if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        chk.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    elif os.name != "nt":
        chk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        chk.bind(("127.0.0.1", srv.port))
        out["port_after_close"] = "FREE"
    except OSError as e:
        out["port_after_close"] = "IN_USE(%s)" % e
    finally:
        chk.close()
    shutil.rmtree(tmp, ignore_errors=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("%-42s %s" % ("TRUONG HOP", "KET QUA (so lan) | loi | Connection"))
    for k, v in out["cases"].items():
        print("%-42s %s | %s | %s | unread=%s" % (k, v["verdicts"], v["errors"] or "-", v["connection_header"], v["server_unread_bytes_at_close"]))
    print("urllib hai POST (nhu test):", out["urllib_sequence_like_test"])
    print("cong sau khi dong may chu:", out["port_after_close"])
    print("Python %s | %s | goc ung dung: %s" % (out["python"], out["platform"], ROOT))
    print("urllib GET traversal (nhu test that):", out["urllib_get_traversal_like_tests"])
    print("Ngoai le phia may chu:", out["server_side_exceptions"] or "khong")
    print("Tep ket qua day du:", os.path.abspath(a.out))
    print("Tep nhat ky man hinh:", logpath)
    sys.stdout = tee.o
    tee.f.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
