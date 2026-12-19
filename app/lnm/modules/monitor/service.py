"""Dich vu giam sat: danh sach thiet bi do nguoi dung chon, ping dinh ky, su co (mat/co lai, do tre cao), luu tru JSON.
Mac dinh TAT: chi ping khi nguoi dung bam 'Bat dau' (hoac da bat 'tu chay'). Thiet bi that bai khi chay lenh ping (TOOL_ERROR)
khong bi tinh la mat ket noi. Khong co hanh dong len thiet bi: chi ping va ghi nhan."""
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from . import engine as E
from . import pinger as P

GROUPS = ("router", "switch", "may_chu_his", "pacs", "may_chu", "khac")
MAX_TARGETS = 100
MAX_NAME = 60


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _secs(a: str, b: str) -> int:
    return max(0, int((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()))


class MonitorService:
    def __init__(self, data_dir: str, ping_fn: Callable[..., Dict[str, Any]],
                 now_fn: Optional[Callable[[], datetime]] = None, logger: Any = None,
                 on_event: Optional[Callable[[Dict[str, Any]], None]] = None):
        self._on_event = on_event       # B8.4: goi lai khi mo/dong su co (chi nhan dict; loi trong callback khong anh huong giam sat)
        self.path = os.path.join(data_dir, "monitor.json")
        self._ping = ping_fn            # duoc truyen tu ngoai (lnm_ui.pinger.ping_once); lnm/ khong chay lenh he thong
        self._now = now_fn or _local_now
        self._log = logger
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.params = E.MonitorParams()
        self.targets: List[Dict[str, Any]] = []
        self.incidents: List[Dict[str, Any]] = []
        self.states: Dict[str, Dict[str, Any]] = {}
        self._seq = {"target": 0, "incident": 0}
        self.load_problem: Optional[str] = None
        self.tool_error: Optional[str] = None
        self.last_tick_at: Optional[str] = None
        self._load()

    # ---------------------------------------------------------------- luu tru
    def _load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if not isinstance(d, dict) or d.get("version") != 1:
                raise ValueError("version")
            self.params = E.params_from_dict(d.get("params") or {})
            self.targets = [self._check_target(t) for t in d.get("targets", [])]
            self.incidents = [i for i in d.get("incidents", []) if isinstance(i, dict) and i.get("kind") in ("DOWN", "HIGH_LATENCY")]
            ids = {t["id"] for t in self.targets}
            self.states = {k: v for k, v in (d.get("states") or {}).items() if k in ids and isinstance(v, dict)}
            self._seq = {"target": int(d["seq"]["target"]), "incident": int(d["seq"]["incident"])}
        except FileNotFoundError:
            return
        except (ValueError, KeyError, TypeError, OSError) as e:
            self.load_problem = "Tep monitor.json hong (%s); da chuyen sang monitor.json.corrupt va bat dau lai." % type(e).__name__
            try:
                os.replace(self.path, self.path + ".corrupt")
            except OSError:
                pass
            self.params, self.targets, self.incidents, self.states = E.MonitorParams(), [], [], {}
            self._seq = {"target": 0, "incident": 0}

    def _check_target(self, t: Dict[str, Any]) -> Dict[str, Any]:
        return {"id": str(t["id"]), "name": self._name(t["name"]), "ip": P.validate_ip(t["ip"]),
                "group": t.get("group") if t.get("group") in GROUPS else "khac", "enabled": bool(t.get("enabled", True))}

    @staticmethod
    def _name(v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("Ten thiet bi phai la chuoi.")
        s = " ".join(v.split())
        if not s or len(s) > MAX_NAME or any(ord(c) < 32 for c in s):
            raise ValueError("Ten thiet bi khong hop le (1-%d ky tu)." % MAX_NAME)
        return s

    def _save(self) -> None:
        d = {"version": 1, "params": asdict(self.params), "targets": self.targets, "incidents": self.incidents,
             "states": self.states, "seq": self._seq}
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    # ---------------------------------------------------------------- cau hinh / thiet bi
    def add_target(self, name: Any, ip: Any, group: Any = "khac") -> Dict[str, Any]:
        with self._lock:
            if len(self.targets) >= MAX_TARGETS:
                raise ValueError("Toi da %d thiet bi." % MAX_TARGETS)
            ip = P.validate_ip(ip)
            if any(t["ip"] == ip for t in self.targets):
                raise ValueError("Dia chi %s da co trong danh sach." % ip)
            if group not in GROUPS:
                raise ValueError("Nhom khong hop le.")
            self._seq["target"] += 1
            t = {"id": "t-%03d" % self._seq["target"], "name": self._name(name), "ip": ip, "group": group, "enabled": True}
            self.targets.append(t)
            self.states[t["id"]] = E.new_state()
            self._save()
            return dict(t)

    def remove_target(self, tid: Any) -> None:
        with self._lock:
            t = self._target(tid)
            now = self._now().isoformat(timespec="seconds")
            for i in self.incidents:
                if i["target_id"] == t["id"] and i["ended_at"] is None:
                    self._close(i, now, now, "TARGET_REMOVED")
            self.targets = [x for x in self.targets if x["id"] != t["id"]]
            self.states.pop(t["id"], None)
            self._save()

    def set_enabled(self, tid: Any, enabled: Any) -> None:
        if not isinstance(enabled, bool):
            raise ValueError("enabled phai la true/false.")
        with self._lock:
            t = self._target(tid)
            t["enabled"] = enabled
            if not enabled:
                self.states[t["id"]] = E.new_state()          # tat giam sat: bo trang thai cu, dong su co dang mo
                now = self._now().isoformat(timespec="seconds")
                for i in self.incidents:
                    if i["target_id"] == t["id"] and i["ended_at"] is None:
                        self._close(i, now, now, "MONITORING_DISABLED")
            self._save()

    def reset_baseline(self, tid: Any) -> None:
        with self._lock:
            t = self._target(tid)
            st = self.states.setdefault(t["id"], E.new_state())
            st.update({"baseline": [], "baseline_ms": None, "threshold_ms": None, "latency": "NO_BASELINE", "high_count": 0,
                       "first_high_at": None, "clear_count": 0})
            now = self._now().isoformat(timespec="seconds")
            for i in self.incidents:
                if i["target_id"] == t["id"] and i["kind"] == "HIGH_LATENCY" and i["ended_at"] is None:
                    self._close(i, now, now, "BASELINE_RESET")
            self._save()

    def update_params(self, d: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self.params = E.params_from_dict(d, self.params)
            self._save()
            return asdict(self.params)

    def _target(self, tid: Any) -> Dict[str, Any]:
        for t in self.targets:
            if t["id"] == tid:
                return t
        raise KeyError(tid)

    # ---------------------------------------------------------------- su co
    def _open(self, t: Dict[str, Any], ev: Dict[str, Any]) -> None:
        self._seq["incident"] += 1
        self.incidents.append({"id": "i-%06d" % self._seq["incident"], "target_id": t["id"], "target_name": t["name"], "ip": t["ip"],
                               "kind": ev["kind"], "started_at": ev["started_at"], "detected_at": ev["detected_at"], "ended_at": None,
                               "duration_s": None, "acknowledged": False, "detail": ev.get("detail", {}), "end_reason": None})
        self._emit("OPEN", self.incidents[-1])

    def _close(self, inc: Dict[str, Any], ended_at: str, detected_at: str, reason: str) -> None:
        inc["ended_at"], inc["duration_s"], inc["end_reason"] = ended_at, _secs(inc["started_at"], ended_at), reason
        inc["restore_detected_at"] = detected_at
        self._emit("CLOSE", inc)

    def _emit(self, op: str, inc: Dict[str, Any]) -> None:
        if self._on_event is None:
            return
        try:
            self._on_event({"op": op, "kind": inc["kind"], "incident_id": inc["id"], "target_name": inc["target_name"], "ip": inc["ip"],
                            "started_at": inc["started_at"], "detected_at": inc["detected_at"], "ended_at": inc["ended_at"],
                            "duration_s": inc["duration_s"], "reason": inc.get("end_reason")})
        except Exception:                                  # noqa: BLE001
            pass

    def _apply(self, t: Dict[str, Any], events: List[Dict[str, Any]]) -> None:
        for ev in events:
            if ev["op"] == "OPEN":
                self._open(t, ev)
            else:
                for i in self.incidents:
                    if i["target_id"] == t["id"] and i["kind"] == ev["kind"] and i["ended_at"] is None:
                        self._close(i, ev["ended_at"], ev["detected_at"], ev.get("reason", ""))
        closed = [i for i in self.incidents if i["ended_at"] is not None]
        extra = len(closed) - self.params.max_closed_incidents
        if extra > 0:
            drop = {i["id"] for i in closed[:extra]}
            self.incidents = [i for i in self.incidents if i["id"] not in drop]

    def ack(self, incident_id: Optional[str] = None) -> int:
        with self._lock:
            n = 0
            for i in self.incidents:
                if i["ended_at"] is None and not i["acknowledged"] and (incident_id in (None, "all") or i["id"] == incident_id):
                    i["acknowledged"] = True
                    n += 1
            if incident_id not in (None, "all") and n == 0 and not any(i["id"] == incident_id for i in self.incidents):
                raise KeyError(incident_id)
            self._save()
            return n

    # ---------------------------------------------------------------- vong ping
    def tick(self) -> None:
        """Mot vong: ping song song moi thiet bi dang bat, roi cap nhat trang thai/su co theo thu tu."""
        with self._lock:
            targets = [dict(t) for t in self.targets if t["enabled"]]
            p = self.params
        if not targets:
            return
        started = self._now().isoformat(timespec="seconds")

        def probe(t: Dict[str, Any]) -> Dict[str, Any]:
            try:
                return self._ping(t["ip"], p.timeout_ms)
            except Exception:                                  # noqa: BLE001  loi chay lenh != mat ket noi
                return {"ok": False, "rtt_ms": None, "error": "TOOL_ERROR"}

        with ThreadPoolExecutor(max_workers=min(8, len(targets))) as ex:
            results = list(ex.map(probe, targets))
        with self._lock:
            self.tool_error = None
            for t, r in zip(targets, results):
                if not any(x["id"] == t["id"] and x["enabled"] for x in self.targets):
                    continue                                    # bi xoa/tat trong luc ping
                if r.get("error") == "TOOL_ERROR":
                    self.tool_error = "Khong chay duoc lenh ping tren may nay: ket qua vong nay bi bo qua (khong tinh la mat ket noi)."
                    continue
                st = self.states.setdefault(t["id"], E.new_state())
                self._apply(t, E.step(st, p, started, bool(r.get("ok")), r.get("rtt_ms")))
            self.last_tick_at = started
            self._save()

    def _loop(self) -> None:
        while not self._stop.is_set():
            t0 = time.monotonic()
            try:
                self.tick()
            except Exception as e:                              # noqa: BLE001
                if self._log:
                    self._log.error("Loi vong giam sat: %s", type(e).__name__)
            self._stop.wait(max(0.5, self.params.interval_s - (time.monotonic() - t0)))

    def start(self) -> None:
        with self._lock:
            if self.running:
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="lnm-monitor", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            th = self._thread
            self._stop.set()
        if th is not None:
            th.join(timeout=10)
        with self._lock:
            self._thread = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    @property
    def autostart(self) -> bool:
        return self.params.autostart

    # ---------------------------------------------------------------- hien thi
    def summary(self) -> Dict[str, Any]:
        with self._lock:
            open_down = [i for i in self.incidents if i["kind"] == "DOWN" and i["ended_at"] is None]
            unacked = [i for i in open_down if not i["acknowledged"]]
            high = [i for i in self.incidents if i["kind"] == "HIGH_LATENCY" and i["ended_at"] is None]
            return {"running": self.running, "targets": len(self.targets), "down": len(open_down), "high_latency": len(high),
                    "unacked_down": len(unacked), "unacked": [{"id": i["id"], "name": i["target_name"], "ip": i["ip"], "since": i["started_at"]} for i in unacked],
                    "tool_error": self.tool_error, "last_tick_at": self.last_tick_at}

    def view(self) -> Dict[str, Any]:
        with self._lock:
            rows = []
            for t in self.targets:
                st = self.states.get(t["id"]) or E.new_state()
                rows.append({**t, "status": st["status"] if t["enabled"] else "DISABLED", "status_since": st["status_since"],
                             "latency": st["latency"] if t["enabled"] else None, "last_rtt_ms": st["last_rtt_ms"], "baseline_ms": st["baseline_ms"],
                             "threshold_ms": st["threshold_ms"], "last_probe_at": st["last_probe_at"], "last_ok_at": st["last_ok_at"],
                             "fail_streak": st["fail_streak"], "baseline_samples": len(st["baseline"])})
            inc = sorted(self.incidents, key=lambda i: i["started_at"], reverse=True)[:300]
            return {"summary": self.summary(), "params": asdict(self.params), "groups": list(GROUPS), "targets": rows,
                    "incidents": [dict(i) for i in inc], "load_problem": self.load_problem,
                    "note": "Chỉ gửi ping (ICMP) tới các thiết bị bạn chọn, và chỉ khi giám sát đang chạy. Độ trễ cao bất thường chỉ là DẤU HIỆU NGHI loop hoặc nghẽn, KHÔNG phải xác nhận nguyên nhân."}
