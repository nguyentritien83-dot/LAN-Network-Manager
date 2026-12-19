"""Bao cao Link Speed (B2b): bang thiet bi, thong ke theo nhom, loc, CSV/JSON. Chi la DU LIEU cho UI sau nay.

 - Do "cu" (STALE) tinh theo thoi diem XEM (`now`), khong theo luc luu: anh chup cu hon stale_after_minutes luon bi danh dau STALE.
 - Thong ke: nhom 10/100/1000/OTHER(Khac)/UNKNOWN, tong cac nhom == tong thiet bi. Thiet bi STALE van nam trong nhom cua no
   nhung duoc dem rieng (stale_count) va tach trong current_by_group.
 - Khong co cot luu luong (Traffic Usage la phan rieng).
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import tempfile
from datetime import datetime
from typing import Any, Dict, List, Optional

from lnm.modules.discovery.models import parse_aware
from lnm.modules.linkspeed import service as SVC
from lnm.modules.linkspeed.models import (GROUP_LABEL_VI, Group, LinkSpeedError, LinkSpeedParams, freshness, map_label)
from lnm.modules.reports.discovery_report import _cell

NOTE = ("Link Speed la toc do lien ket danh dinh cua cong/NIC, KHONG phai luu luong su dung. "
        "Chi gan cho thiet bi noi truc tiep vao cong access co dung mot MAC; cac truong hop con lai la Unknown kem ly do. "
        "Du lieu cu (STALE) khong phai du lieu hien tai.")
COLUMNS = ["ip", "mac", "hostnames", "switch_name", "port_name", "speed_mbps", "group", "group_label", "map_label", "source",
           "attribution_kind", "observed_at", "age_minutes", "freshness", "unknown_reason", "flags", "last_known_speed_mbps"]


def _ipkey(ip: str):
    return tuple(int(x) for x in ip.split("."))


def build_report(store: Any, subnet_id: str, now: datetime, params: Optional[LinkSpeedParams] = None) -> Dict[str, Any]:
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise LinkSpeedError("thoi diem xem phai co mui gio")
    p = params or LinkSpeedParams()
    snaps = SVC.read_snapshots(store, subnet_id)
    if not snaps:
        raise LinkSpeedError("chua co anh chup Link Speed cho '%s'" % subnet_id)
    snap = snaps[-1]
    if (not isinstance(snap, dict) or not isinstance(snap.get("devices"), list) or not isinstance(snap.get("captured_at"), str)
            or not isinstance(snap.get("snapshot_id"), str)):
        raise LinkSpeedError("anh chup Link Speed moi nhat bi hong cau truc")
    rows: List[Dict[str, Any]] = []
    for d in snap["devices"]:
        if not isinstance(d, dict) or not isinstance(d.get("ip"), str) or d.get("group") not in {g.value for g in Group}:
            raise LinkSpeedError("anh chup Link Speed moi nhat co thiet bi hong cau truc")
        obs = None
        if d.get("observed_at") is not None:
            try:
                obs = parse_aware(d["observed_at"])
            except (ValueError, TypeError):
                raise LinkSpeedError("thoi diem quan sat khong hop le")
        fr = freshness(obs, now, p)
        speed = d.get("speed_mbps")
        if speed is not None and (isinstance(speed, bool) or not isinstance(speed, int) or speed <= 0):
            raise LinkSpeedError("toc do khong hop le trong anh chup")
        if (speed is None) != (d["group"] == "UNKNOWN") or (speed is None and not d.get("unknown_reason")):
            raise LinkSpeedError("anh chup khong nhat quan (toc do/nhom/ly do Unknown)")
        lk = d.get("last_known") if isinstance(d.get("last_known"), dict) else {}
        rows.append({
            "ip": d["ip"], "mac": d.get("mac"), "hostnames": list(d.get("hostnames", [])),
            "switch_name": d.get("switch_name"), "port_name": d.get("port_name"), "speed_mbps": speed, "group": d["group"],
            "group_label": GROUP_LABEL_VI[d["group"]], "map_label": map_label(speed, fr == "STALE"), "source": d.get("source"),
            "attribution_kind": d.get("attribution_kind"), "observed_at": d.get("observed_at"),
            "age_minutes": None if obs is None else round((now - obs).total_seconds() / 60.0, 1), "freshness": fr,
            "unknown_reason": d.get("unknown_reason"), "flags": list(d.get("flags", [])),
            "last_known_speed_mbps": lk.get("speed_mbps"),
        })
    rows.sort(key=lambda r: _ipkey(r["ip"]))
    by_group = {g.value: 0 for g in Group}
    current = {g.value: 0 for g in Group}
    stale = 0
    for r in rows:
        by_group[r["group"]] += 1
        if r["freshness"] == "STALE":
            stale += 1
        else:
            current[r["group"]] += 1
    return {"subnet_id": subnet_id, "snapshot_id": snap["snapshot_id"], "captured_at": snap["captured_at"],
            "viewed_at": now.isoformat(), "stale_after_minutes": p.stale_after_minutes, "collector": snap.get("collector"),
            "discovery_scan_id": snap.get("discovery_scan_id"), "source_problems": list(snap.get("source_problems", [])),
            "total": len(rows), "by_group": by_group, "current_by_group": current, "stale_count": stale,
            "note": NOTE, "rows": rows}


def filter_rows(rows: List[Dict[str, Any]], group: Optional[str] = None, stale: Optional[bool] = None,
                reason: Optional[str] = None) -> List[Dict[str, Any]]:
    """Loc theo nhom toc do (10/100/1000/OTHER/UNKNOWN), do cu, hoac ly do Unknown."""
    if group is not None and group not in {g.value for g in Group}:
        raise LinkSpeedError("nhom khong hop le: %s" % group)
    out = []
    for r in rows:
        if group is not None and r["group"] != group:
            continue
        if stale is not None and (r["freshness"] == "STALE") != stale:
            continue
        if reason is not None and r["unknown_reason"] != reason:
            continue
        out.append(r)
    return out


def to_csv(report: Dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in report["rows"]:
        w.writerow([_cell(r[c]) for c in COLUMNS])
    return buf.getvalue()


def to_json(report: Dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2)


def export(store: Any, subnet_id: str, now: datetime, out_dir: str, fmt: str, params: Optional[LinkSpeedParams] = None) -> str:
    if fmt not in ("csv", "json"):
        raise LinkSpeedError("dinh dang bao cao phai la csv hoac json")
    rep = build_report(store, subnet_id, now, params)
    text = to_csv(rep) if fmt == "csv" else to_json(rep)
    safe = re.sub(r"[^A-Za-z0-9_+\-]", "_", rep["snapshot_id"])
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "linkspeed_%s.%s" % (safe, fmt))
    fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".rep.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
    return path
