"""Dung bao cao bang thong tu cac mau bo dem + ket qua Link Speed. HAM THUAN.
Thiet bi chi duoc gan so lieu cua cong khi Link Speed (B2b) da gan duoc thiet bi cho cong do (MAC duy nhat, khong LLDP neighbor,
khong phai thiet bi trung gian...). Cong khong gan duoc van hien o bang cong, kem ly do."""
from datetime import datetime
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .rates import BandwidthParams, port_rate


def _t(s: Any) -> datetime:
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("thoi gian phai co mui gio")
    return dt


def build_port_rates(doc: Mapping[str, Any], params: Optional[BandwidthParams] = None) -> Dict[str, Any]:
    params = params or BandwidthParams()
    problems: List[str] = []
    samples: List[Tuple[datetime, Mapping[str, Any]]] = []
    for i, s in enumerate(doc.get("samples") or []):
        try:
            samples.append((_t(s["observed_at"]), s))
        except (KeyError, ValueError, TypeError) as e:
            problems.append("samples[%d] bi loai: %s" % (i, e))
    samples.sort(key=lambda x: x[0])
    per_switch: Dict[str, List[Tuple[datetime, Mapping[str, Any]]]] = {}
    for t, s in samples:
        for sw in s.get("switches") or []:
            if isinstance(sw, dict) and isinstance(sw.get("switch_id"), str):
                per_switch.setdefault(sw["switch_id"], []).append((t, sw))
    switches: List[Dict[str, Any]] = []
    for sid, seq in sorted(per_switch.items()):
        t_cur, cur = seq[-1]
        rec: Dict[str, Any] = {"switch_id": sid, "name": cur.get("name") or sid, "observed_at": t_cur.isoformat(), "ports": [], "status": "OK"}
        if not cur.get("ok"):
            rec["status"] = "SWITCH_DATA_NOT_READ"
        elif len(seq) < 2:
            rec["status"] = "NO_BASELINE"
        else:
            t_prev, prev = seq[-2]
            rec["baseline_at"] = t_prev.isoformat()
            prev_ports = {p.get("ifindex"): p for p in prev.get("ports") or [] if isinstance(p, dict)}
            interval = (t_cur - t_prev).total_seconds()
            for p in cur.get("ports") or []:
                base = {"switch_id": sid, "switch_name": rec["name"], "ifindex": p.get("ifindex"), "name": p.get("name"),
                        "oper_status": p.get("oper_status"), "speed_mbps": p.get("speed_mbps"), "counter_bits": p.get("counter_bits"),
                        "observed_at": rec["observed_at"], "baseline_at": rec["baseline_at"]}
                pp = prev_ports.get(p.get("ifindex"))
                if pp is None or not prev.get("ok"):
                    base.update({"in_bps": None, "out_bps": None, "in_util_pct": None, "out_util_pct": None, "status": "NO_BASELINE_FOR_PORT",
                                 "in_reason": None, "out_reason": None, "wrapped": False, "interval_s": interval})
                else:
                    base.update(port_rate(pp, p, interval, params))
                rec["ports"].append(base)
        switches.append(rec)
    return {"switches": switches, "problems": problems}


def build_device_rows(linkspeed_rows: Sequence[Mapping[str, Any]], port_report: Mapping[str, Any]) -> List[Dict[str, Any]]:
    idx = {(p["switch_id"], p["ifindex"]): p for s in port_report["switches"] for p in s["ports"]}
    sw_status = {s["switch_id"]: s["status"] for s in port_report["switches"]}
    rows: List[Dict[str, Any]] = []
    for r in linkspeed_rows:
        row = {"ip": r.get("ip"), "mac": r.get("mac"), "hostnames": r.get("hostnames", []), "switch": r.get("switch_name") or r.get("switch_id"),
               "port": r.get("port_name"), "upload_bps": None, "download_bps": None, "upload_util_pct": None, "download_util_pct": None,
               "link_mbps": r.get("speed_mbps"), "status": "NO_DATA", "reason": None}
        attributed = r.get("speed_mbps") is not None and r.get("switch_id") is not None
        if not attributed:
            row["status"], row["reason"] = "NOT_ATTRIBUTED", r.get("unknown_reason") or "NO_PORT"
        else:
            p = idx.get((r["switch_id"], r.get("port_ifindex")))
            if p is None:
                row["status"], row["reason"] = "NO_DATA", sw_status.get(r["switch_id"], "NO_COUNTER_SAMPLES_FOR_SWITCH")
            elif p["status"] in ("OK", "PARTIAL", "PORT_NOT_UP"):
                row.update({"upload_bps": p["in_bps"], "download_bps": p["out_bps"], "upload_util_pct": p["in_util_pct"],
                            "download_util_pct": p["out_util_pct"], "status": p["status"], "reason": p["in_reason"] or p["out_reason"]})
            else:
                row["status"], row["reason"] = p["status"], p["in_reason"] or p["out_reason"]
        rows.append(row)
    rows.sort(key=lambda x: -((x["upload_bps"] or 0) + (x["download_bps"] or 0)))
    return rows
