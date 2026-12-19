"""LNM B6 - may chu web CUC BO (chi 127.0.0.1) cho giao dien. Thu vien chuan, khong phu thuoc ngoai.

An toan: chi bind loopback; kiem tra Host (chong DNS rebinding); moi POST can token ngau nhien theo tien trinh (chong CSRF);
gioi han kich thuoc yeu cau; chi phuc vu 3 tep tinh co ten co dinh + tep bao cao nam trong thu muc bao cao; CSP chan script ngoai.
"""
from __future__ import annotations
from . import lanview, speed

import json
import re
import os
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from lnm.core.logging_setup import redact
from lnm_ui import views
from lnm_ui.app_core import AppController, UiError

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "application/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8")}
MAX_BODY = 64 * 1024
# B7.3 - nhanh tu choi POST: doc-vut than yeu cau CO GIOI HAN truoc khi dong (tranh Windows loai phan hoi 403 da gui, WinError 10053)
DRAIN_MAX = MAX_BODY          # toi da so byte than bi doc bo khi tu choi (khong bao gio doc vo han)
DRAIN_TIMEOUT = 2.0           # han muc TONG (giay) cho viec doc bo; chong may khach gui cham (slowloris)
BODY_TIMEOUT = 10.0           # han muc TONG (giay) nhan than cua POST hop le; qua han -> 408 va dong
CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def _is_windows() -> bool:
    return os.name == "nt"


class LnmServer(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self) -> None:
        # Tren Windows SO_REUSEADDR cho phep nhieu tien trinh cung bind mot cong (khac Linux) -> khong dung; dung dac quyen cong rieng.
        if _is_windows():
            self.allow_reuse_address = False
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, ctl: AppController, port: int = 0):
        self.ctl = ctl
        self.token = secrets.token_urlsafe(24)
        self.shutdown_requested = threading.Event()
        super().__init__(("127.0.0.1", port), Handler)
        self.port = self.server_address[1]

    def allowed_hosts(self):
        return {"127.0.0.1:%d" % self.port, "localhost:%d" % self.port}


class Handler(BaseHTTPRequestHandler):
    server_version = "LNM-UI"
    sys_version = ""

    def log_message(self, fmt, *args):                       # nhat ky qua logger co loc bi mat
        try:
            line = re.sub(r"\?\S*", "?<an>", fmt % args)             # khong ghi chuoi truy van (co the chua gia tri nhay cam)
            self.server.ctl.log.info("HTTP %s", redact(line))
        except Exception:
            pass

    # ---------- tien ich
    def _send(self, status: int, body: bytes, ctype: str, extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", CSP)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, obj: Any) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _content_length(self):
        """(n, ok). ok=False neu Transfer-Encoding, Content-Length lap/khong phai so thap phan/qua dai (chong request smuggling): khi do KHONG doc than."""
        if self.headers.get("Transfer-Encoding") is not None:
            return 0, False
        vals = self.headers.get_all("Content-Length") or []
        if not vals:
            return 0, True
        v = vals[0].strip()
        if len(vals) != 1 or not (v.isascii() and v.isdigit()) or len(v) > 12:
            return 0, False
        return int(v), True

    def _drain_body(self) -> int:
        """Doc bo toi da DRAIN_MAX byte than da khai bao trong tong DRAIN_TIMEOUT giay; tra so byte da bo. Khong nem ngoai le."""
        n, ok = self._content_length()
        if not ok or n <= 0:
            return 0
        want = min(n, DRAIN_MAX)
        deadline = time.monotonic() + DRAIN_TIMEOUT
        got = 0
        try:
            while got < want:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                self.connection.settimeout(left)
                chunk = self.rfile.read1(min(65536, want - got))
                if not chunk:
                    break
                got += len(chunk)
        except (OSError, ValueError):
            pass
        return got

    def _reject(self, status: int, obj: Any, drain: bool = True) -> None:
        """Tu choi: phan hoi kem Connection: close, dong chieu ghi, doc bo than (co gioi han) roi de may chu dong ket noi."""
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", {"Connection": "close"})
        self.close_connection = True
        try:
            self.wfile.flush()
            self.connection.shutdown(1)                 # 1 = SHUT_WR (chi dong chieu ghi)
        except OSError:
            pass
        if drain:
            self._drain_body()

    def _read_body(self, n: int) -> bytes:
        """Doc dung n byte than trong tong BODY_TIMEOUT giay. Qua han -> TimeoutError; ket noi dong som -> ConnectionError."""
        deadline = time.monotonic() + BODY_TIMEOUT
        buf = b""
        while len(buf) < n:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("body timeout")
            self.connection.settimeout(left)
            try:
                chunk = self.rfile.read1(n - len(buf))
            except OSError:
                if time.monotonic() >= deadline - 0.05:
                    raise TimeoutError("body timeout")
                raise ConnectionError("body read failed")
            if not chunk:
                raise ConnectionError("body truncated")
            buf += chunk
        return buf

    def _host_ok(self) -> bool:
        return (self.headers.get("Host") or "") in self.server.allowed_hosts()

    def _fail(self, e: UiError) -> None:
        self._json(e.status, {"error": {"code": e.code, "message": e.message}})

    # ---------- GET
    def do_GET(self) -> None:                                  # noqa: N802
        try:
            if not self._host_ok():
                return self._json(403, {"error": {"code": "BAD_HOST", "message": "Host khong hop le."}})
            u = urlparse(self.path)
            if u.path in STATIC:
                fn, ct = STATIC[u.path]
                with open(os.path.join(STATIC_DIR, fn), "rb") as f:
                    body = f.read()
                if fn == "index.html":
                    body = body.replace(b"__LNM_TOKEN__", self.server.token.encode("ascii"))
                return self._send(200, body, ct)
            if u.path.startswith("/api/"):
                return self._api_get(u.path, parse_qs(u.query))
            return self._json(404, {"error": {"code": "NOT_FOUND", "message": "Khong thay."}})
        except UiError as e:
            self._fail(e)
        except Exception as e:                                  # noqa: BLE001
            self.server.ctl.log.error("Loi GET %s: %s", self.path, type(e).__name__)
            self._json(500, {"error": {"code": "INTERNAL", "message": "Loi noi bo; xem nhat ky."}})

    def _subnet_arg(self, q) -> str:
        v = (q.get("subnet") or [""])[0]
        if not v:
            raise UiError(400, "MISSING_SUBNET", "Thieu tham so subnet.")
        return v

    def _api_get(self, path: str, q) -> None:
        c: AppController = self.server.ctl
        if path == "/api/state":
            return self._json(200, c.state())
        if path == "/api/subnets":
            return self._json(200, c.subnets())
        if path == "/api/job":
            return self._json(200, {"job": c.job()})
        if path == "/api/history":
            return self._json(200, c.history())
        if path == "/api/lan":
            return self._json(200, lanview.load(c.data_dir))
        if path == "/api/reports":
            return self._json(200, c.list_reports())
        if path == "/api/dashboard":
            subs = c.subnets()["subnets"]
            snaps = {s["subnet_id"]: c.snapshot_view(s["subnet_id"]) for s in subs}
            return self._json(200, views.dashboard(subs, snaps, c.multi_view(), c.state()))
        if path == "/api/alerts":
            subs = c.subnets()["subnets"]
            snaps = {s["subnet_id"]: c.snapshot_view(s["subnet_id"]) for s in subs}
            return self._json(200, views.alerts_all(subs, snaps, c.multi_view()))
        if path in ("/api/discovery", "/api/linkspeed", "/api/topology", "/api/snapshot", "/api/bandwidth"):
            sid = self._subnet_arg(q)
            v = c.snapshot_view(sid)
            if not v.get("available"):
                return self._json(200, v)
            fn = {"/api/discovery": views.discovery_view, "/api/linkspeed": views.linkspeed_view, "/api/topology": views.topology_view,
                  "/api/bandwidth": lambda vv: views.bandwidth_view(vv, c.bandwidth_doc())}.get(path)
            if fn is None:
                return self._json(200, {"available": True, "subnet_id": sid, "snapshot": v["snapshot"], "integrity": v["integrity"], "steps": v["steps"]})
            out = fn(v)
            out["subnet_id"], out["cidr"], out["snapshot_id"], out["integrity"] = sid, v["cidr"], v["snapshot"]["snapshot_id"], v["integrity"]
            return self._json(200, out)
        if path == "/api/monitor":
            return self._json(200, c.monitor().view())
        if path == "/api/notify":
            return self._json(200, c.notify_status())
        if path == "/api/monitor/summary":
            return self._json(200, c.monitor().summary())
        if path == "/api/multi":
            return self._json(200, c.multi_view())
        if path == "/api/download":
            rel = (q.get("path") or [""])[0]
            p = c.report_path(rel)
            with open(p, "rb") as f:
                body = f.read()
            ct = "text/csv; charset=utf-8" if p.endswith(".csv") else "application/json; charset=utf-8"
            return self._send(200, body, ct, {"Content-Disposition": 'attachment; filename="%s"' % os.path.basename(p).replace('"', "")})
        raise UiError(404, "NOT_FOUND", "Khong thay.")

    # ---------- POST
    def do_POST(self) -> None:                                 # noqa: N802
        try:
            if not self._host_ok():
                return self._reject(403, {"error": {"code": "BAD_HOST", "message": "Host khong hop le."}})
            if not secrets.compare_digest(self.headers.get("X-LNM-Token") or "", self.server.token):
                return self._reject(403, {"error": {"code": "BAD_TOKEN", "message": "Thieu hoac sai token yeu cau."}})
            n, ok = self._content_length()
            if not ok or n > MAX_BODY:
                return self._reject(413, {"error": {"code": "TOO_LARGE", "message": "Yeu cau qua lon."}})
            try:
                raw = self._read_body(n) if n else b"{}"
            except TimeoutError:
                return self._reject(408, {"error": {"code": "TIMEOUT", "message": "Het thoi gian nhan noi dung yeu cau."}}, drain=False)
            except ConnectionError:
                self.close_connection = True
                return
            try:
                body = json.loads(raw.decode("utf-8")) if raw.strip() else {}
            except (ValueError, UnicodeDecodeError):
                raise UiError(400, "BAD_JSON", "Noi dung khong phai JSON.")
            if not isinstance(body, dict):
                raise UiError(400, "BAD_JSON", "Noi dung phai la doi tuong JSON.")
            c: AppController = self.server.ctl
            p = urlparse(self.path).path
            if p == "/api/profile":
                return self._json(200, c.select_profile(body.get("profile")))
            if p == "/api/subnets":
                return self._json(200, c.add_subnet(body.get("cidr"), body.get("name"), body.get("exclusions")))
            if p == "/api/subnets/exclusions":
                return self._json(200, c.set_exclusions(body.get("subnet_id"), body.get("exclusions")))
            if p == "/api/run":
                return self._json(202, {"job": c.start_run(body.get("subnet_ids"))})
            if p == "/api/lan/refresh":
                try:
                    return self._json(200, lanview.refresh(c.data_dir))
                except OSError:
                    raise UiError(500, "ARP", "Khong doc duoc bang ARP (lenh arp -a).")
            if p == "/api/lan/speed":
                try:
                    return self._json(200, speed.measure())
                except OSError:
                    raise UiError(500, "SPEED", "Khong do duoc toc do card mang (can Windows 10/11).")
            if p == "/api/lan/label":
                try:
                    return self._json(200, lanview.set_label(c.data_dir, body.get("mac"), body.get("label")))
                except (KeyError, TypeError):
                    raise UiError(404, "NOT_FOUND", "Khong thay thiet bi.")
            if p == "/api/notify/test":
                return self._json(200, c.notify_test())
            if p.startswith("/api/monitor/"):
                m = c.monitor()
                try:
                    if p == "/api/monitor/target":
                        return self._json(200, m.add_target(body.get("name"), body.get("ip"), body.get("group") or "khac"))
                    if p == "/api/monitor/target/delete":
                        m.remove_target(body.get("id"))
                        return self._json(200, {"ok": True})
                    if p == "/api/monitor/target/toggle":
                        m.set_enabled(body.get("id"), body.get("enabled"))
                        return self._json(200, {"ok": True})
                    if p == "/api/monitor/baseline/reset":
                        m.reset_baseline(body.get("id"))
                        return self._json(200, {"ok": True})
                    if p == "/api/monitor/start":
                        m.start()
                        return self._json(200, m.summary())
                    if p == "/api/monitor/stop":
                        m.stop()
                        return self._json(200, m.summary())
                    if p == "/api/monitor/ack":
                        return self._json(200, {"acknowledged": m.ack(body.get("id"))})
                    if p == "/api/monitor/params":
                        return self._json(200, {"params": m.update_params(body)})
                except KeyError:
                    raise UiError(404, "NOT_FOUND", "Khong thay thiet bi hoac su co.")
                except ValueError as e:
                    raise UiError(400, "BAD_REQUEST", str(e))
            if p == "/api/export":
                return self._json(200, c.export(body.get("scope"), body.get("subnet_id"), body.get("format")))
            if p == "/api/shutdown":
                if c.job() and c.job()["state"] == "RUNNING":
                    raise UiError(409, "BUSY", "Dang co tac vu chay; cho hoan tat roi thoat.")
                self._json(200, {"ok": True})
                self.server.shutdown_requested.set()
                return
            raise UiError(404, "NOT_FOUND", "Khong thay.")
        except UiError as e:
            self._fail(e)
        except Exception as e:                                  # noqa: BLE001
            self.server.ctl.log.error("Loi POST %s: %s", self.path, type(e).__name__)
            self._json(500, {"error": {"code": "INTERNAL", "message": "Loi noi bo; xem nhat ky."}})


def serve(ctl: AppController, port: int = 8765, open_browser: bool = False) -> None:
    srv = LnmServer(ctl, port)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    url = "http://127.0.0.1:%d/" % srv.port
    print("LAN Network Manager (Demo/Fixture) dang chay tai %s  -  nhan Ctrl+C hoac bam 'Thoat ung dung' de dong." % url)
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        while not srv.shutdown_requested.wait(0.5):
            pass
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        srv.server_close()
        ctl.close()
        print("Da dong ung dung.")
