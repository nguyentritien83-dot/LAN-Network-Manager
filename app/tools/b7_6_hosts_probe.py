"""Xac minh test etc/hosts-ok2: may chu co NHAN duoc yeu cau khong? Chi 127.0.0.1, du lieu tam, khong sua ung dung.
Dung: py -3.14 tools\\b7_6_hosts_probe.py [--n 100] [--out ket_qua.json]"""
import argparse
import json
import os
import socket
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lnm_ui.app_core import AppController      # noqa: E402
from lnm_ui import server as S                 # noqa: E402

HOSTS = "/api/download?path=../../etc/hosts"
CONTROL = "/api/download?path=export-x/../../../zzz/qqq"


def verdict(hosts, control):
    """Moi phan tu: {"status": int|None, "server_got": bool}."""
    if any(r["status"] == 200 for r in hosts):
        return "FAIL_MAY_CHU_TRA_200"
    if not control or any(r["status"] not in (400, 404) or not r["server_got"] for r in control):
        return "INCONCLUSIVE_DOI_CHUNG_LOI"
    lost = [r for r in hosts if r["status"] not in (400, 404)]
    if not lost:
        return "KHONG_TAI_HIEN"
    if any(r["server_got"] for r in lost):
        return "CAN_DIEU_TRA_MAY_CHU_DA_NHAN_NHUNG_PHAN_HOI_MAT"
    return "CAT_TRUOC_KHI_TOI_UNG_DUNG"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    got = []

    class Probe(S.Handler):
        def parse_request(self):
            got.append(self.raw_requestline.decode("iso-8859-1").strip())
            return super().parse_request()

    class Quiet(S.LnmServer):
        def handle_error(self, request, client_address):
            pass

    ctl = AppController(tempfile.mkdtemp(prefix="lnm_probe_"))
    srv = Quiet(ctl, 0)
    srv.RequestHandlerClass = Probe
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def one(path):
        del got[:]
        buf, err = b"", None
        try:
            with socket.create_connection(("127.0.0.1", srv.port), timeout=5) as s:
                s.sendall(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Type: application/json\r\n\r\n" % (path, srv.port)).encode("ascii"))
                while True:
                    d = s.recv(65536)
                    if not d:
                        break
                    buf += d
        except OSError as e:
            err = "%s %s" % (type(e).__name__, getattr(e, "winerror", None) or e.errno)
        time.sleep(0.05)
        status = int(buf.split(b" ", 2)[1]) if buf.startswith(b"HTTP/") else None
        return {"status": status, "server_got": any(path in line for line in got), "client_error": err}

    control, hosts = [], []
    for _ in range(a.n):
        control.append(one(CONTROL))
        hosts.append(one(HOSTS))
    srv.shutdown()
    srv.server_close()
    ctl.close()
    res = {"verdict": verdict(hosts, control), "n": a.n, "platform": sys.platform, "python": sys.version.split()[0],
           "hosts_lost": sum(r["status"] not in (400, 404) for r in hosts),
           "hosts_server_got": sum(r["server_got"] for r in hosts),
           "client_errors": sorted({r["client_error"] for r in hosts if r["client_error"]}), "hosts": hosts, "control": control}
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("hosts", "control")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
