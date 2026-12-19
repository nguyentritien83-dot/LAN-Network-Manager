"""May trang thai giam sat. HAM THUAN (khong I/O, khong dong ho: thoi gian truyen vao). Cac tham so la TAM (PROVISIONAL), chinh duoc.

Muc ket noi: UNKNOWN -> UP / DOWN. DOWN khi that bai LIEN TIEP >= down_after_failures; gio mat = gio lan ping that bai DAU TIEN cua chuoi;
gio co lai = gio lan ping thanh cong DAU TIEN sau do (khi du up_after_successes).
Do tre cao bat thuong: so voi nen (trung vi cua cac RTT gan day luc binh thuong). Chi canh bao khi da co du mau nen
(baseline_min_samples) va RTT > max(nen*factor, nen+min_excess_ms) LIEN TIEP latency_consecutive lan. Mau cao KHONG duoc dua vao nen
(tranh nen bi keo len khi su co keo dai). Day la DAU HIEU NGHI (loop/nghen), KHONG phai xac nhan nguyen nhan.
"""
from dataclasses import dataclass, asdict
from statistics import median
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class MonitorParams:
    interval_s: int = 10
    timeout_ms: int = 2000
    down_after_failures: int = 3
    up_after_successes: int = 1
    baseline_window: int = 60
    baseline_min_samples: int = 20
    latency_factor: float = 3.0
    latency_min_excess_ms: float = 20.0
    latency_consecutive: int = 3
    latency_clear_consecutive: int = 3
    max_closed_incidents: int = 1000
    autostart: bool = False


BOUNDS = {"interval_s": (5, 3600), "timeout_ms": (200, 10000), "down_after_failures": (1, 20), "up_after_successes": (1, 20),
          "baseline_window": (10, 500), "baseline_min_samples": (5, 500), "latency_factor": (1.2, 100.0),
          "latency_min_excess_ms": (1.0, 10000.0), "latency_consecutive": (1, 50), "latency_clear_consecutive": (1, 50),
          "max_closed_incidents": (50, 10000)}


def params_from_dict(d: Dict[str, Any], base: Optional[MonitorParams] = None) -> MonitorParams:
    cur = asdict(base or MonitorParams())
    for k, v in (d or {}).items():
        if k not in cur:
            raise ValueError("tham so khong biet: %s" % k)
        if k == "autostart":
            if not isinstance(v, bool):
                raise ValueError("autostart phai la true/false")
        else:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError("%s phai la so" % k)
            lo, hi = BOUNDS[k]
            if not (lo <= v <= hi):
                raise ValueError("%s phai trong khoang [%s, %s]" % (k, lo, hi))
            if isinstance(cur[k], int):
                if v != int(v):
                    raise ValueError("%s phai la so nguyen" % k)
                v = int(v)
            else:
                v = float(v)
        cur[k] = v
    if cur["baseline_min_samples"] > cur["baseline_window"]:
        raise ValueError("baseline_min_samples khong duoc lon hon baseline_window")
    return MonitorParams(**cur)


def new_state() -> Dict[str, Any]:
    return {"status": "UNKNOWN", "status_since": None, "fail_streak": 0, "first_fail_at": None, "ok_streak": 0, "first_ok_at": None,
            "last_probe_at": None, "last_ok_at": None, "last_rtt_ms": None, "baseline": [], "baseline_ms": None, "threshold_ms": None,
            "latency": "NO_BASELINE", "high_count": 0, "first_high_at": None, "clear_count": 0}


def _latency(st: Dict[str, Any], p: MonitorParams, now: str, rtt: float) -> List[Dict[str, Any]]:
    ev: List[Dict[str, Any]] = []
    base: List[float] = st["baseline"]
    ready = len(base) >= p.baseline_min_samples
    thr = None
    if ready:
        b = median(base)
        thr = max(b * p.latency_factor, b + p.latency_min_excess_ms)
        st["baseline_ms"], st["threshold_ms"] = round(b, 2), round(thr, 2)
    if st["latency"] == "HIGH":
        st["clear_count"] = st["clear_count"] + 1 if (ready and rtt <= thr) else 0
        if st["clear_count"] >= p.latency_clear_consecutive:
            ev.append({"op": "CLOSE", "kind": "HIGH_LATENCY", "ended_at": now, "detected_at": now, "reason": "RECOVERED"})
            st["latency"], st["clear_count"], st["high_count"], st["first_high_at"] = "NORMAL", 0, 0, None
        return ev
    if ready and rtt > thr:
        if st["high_count"] == 0:
            st["first_high_at"] = now
        st["high_count"] += 1
        if st["high_count"] >= p.latency_consecutive:
            st["latency"], st["clear_count"] = "HIGH", 0
            ev.append({"op": "OPEN", "kind": "HIGH_LATENCY", "started_at": st["first_high_at"], "detected_at": now,
                       "detail": {"rtt_ms": rtt, "baseline_ms": st["baseline_ms"], "threshold_ms": st["threshold_ms"],
                                  "meaning": "NGHI loop/nghen; KHONG phai xac nhan nguyen nhan"}})
        return ev
    st["high_count"], st["first_high_at"] = 0, None          # mau binh thuong: moi duoc dua vao nen
    base.append(rtt)
    del base[:-p.baseline_window]
    st["latency"] = "NORMAL" if len(base) >= p.baseline_min_samples else "NO_BASELINE"
    return ev


def step(st: Dict[str, Any], p: MonitorParams, now: str, ok: bool, rtt_ms: Optional[float]) -> List[Dict[str, Any]]:
    """Cap nhat trang thai (tai cho) voi mot ket qua ping; tra danh sach thay doi su co (OPEN/CLOSE)."""
    ev: List[Dict[str, Any]] = []
    st["last_probe_at"] = now
    if ok:
        st["fail_streak"], st["first_fail_at"] = 0, None
        if st["ok_streak"] == 0:
            st["first_ok_at"] = now
        st["ok_streak"] += 1
        st["last_ok_at"] = now
        st["last_rtt_ms"] = rtt_ms
        if st["status"] == "DOWN":
            if st["ok_streak"] >= p.up_after_successes:
                ev.append({"op": "CLOSE", "kind": "DOWN", "ended_at": st["first_ok_at"], "detected_at": now, "reason": "RECOVERED"})
                st["status"], st["status_since"] = "UP", st["first_ok_at"]
        elif st["status"] == "UNKNOWN":
            st["status"], st["status_since"] = "UP", now
        if st["status"] == "UP" and rtt_ms is not None:
            ev += _latency(st, p, now, rtt_ms)
        return ev
    st["ok_streak"], st["first_ok_at"], st["last_rtt_ms"] = 0, None, None
    if st["fail_streak"] == 0:
        st["first_fail_at"] = now
    st["fail_streak"] += 1
    if st["status"] != "DOWN" and st["fail_streak"] >= p.down_after_failures:
        if st["latency"] == "HIGH":
            ev.append({"op": "CLOSE", "kind": "HIGH_LATENCY", "ended_at": now, "detected_at": now, "reason": "SUPERSEDED_BY_DOWN"})
        st["latency"] = "NORMAL" if len(st["baseline"]) >= p.baseline_min_samples else "NO_BASELINE"
        st["high_count"], st["first_high_at"], st["clear_count"] = 0, None, 0
        ev.append({"op": "OPEN", "kind": "DOWN", "started_at": st["first_fail_at"], "detected_at": now,
                   "detail": {"failures": st["fail_streak"]}})
        st["status"], st["status_since"] = "DOWN", st["first_fail_at"]
    return ev
