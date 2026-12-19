"""Bao cao ket qua Discovery (B2): CSV va JSON tu lich su da luu.

 - Chi dua cac truong trong danh sach cho phep vao bao cao (khong chuyen tiep truong la tu adapter).
 - CSV: vo hieu hoa o bat dau bang = + - @ (chen cong thuc), tab hoac xuong dong.
 - Luon co thong ke du 5 trang thai va ghi chu POSSIBLY_FREE khong bao dam IP trong.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import tempfile
from typing import Any, Dict, List

from lnm.core.errors import StorageError
from lnm.modules.discovery import history as H
from lnm.modules.discovery.models import DiscoveryError, HistoryUnreadable, IpStatus

NOTE = ("POSSIBLY_FREE chi la kha nang IP chua duoc su dung, KHONG phai xac nhan IP trong. "
        "Khong ket luan IP trong chi dua vao viec ping khong phan hoi.")
COLUMNS = ["ip", "status", "confidence", "reason", "macs", "mac", "hostnames", "flags", "evidence",
           "icmp_state", "arp_state", "probe_ok", "free_chain_scans", "free_chain_days", "free_chain_span_hours"]


def _ip_key(ip: str):
    return tuple(int(x) for x in ip.split("."))


def build_report(store: Any, subnet_id: str) -> Dict[str, Any]:
    name = "scans_" + subnet_id
    try:
        data = store.read(name, default=None)
    except StorageError as e:
        raise HistoryUnreadable("khong doc duoc lich su: %s" % e)
    if data is None or not isinstance(data, dict) or not isinstance(data.get("scans"), list) or not data["scans"]:
        raise DiscoveryError("chua co lich su quet cho '%s'" % subnet_id)
    cidr = data.get("cidr")
    views = H.annotate_history(data["scans"], cidr)
    if not views[-1].ok:
        raise DiscoveryError("ban ghi quet moi nhat bi hong cau truc: %s" % views[-1].reason)
    rec = data["scans"][-1]
    rows: List[Dict[str, Any]] = []
    for r in sorted(rec["results"], key=lambda x: _ip_key(x["ip"])):
        chain = r.get("free_chain") or {}
        rows.append({
            "ip": r["ip"], "status": r["status"], "confidence": r["confidence"], "reason": r.get("reason", ""),
            "macs": list(r.get("macs", [])), "mac": r.get("mac"), "hostnames": list(r.get("hostnames", [])),
            "flags": list(r.get("flags", [])), "evidence": [e["kind"] + ":" + e["strength"] for e in r.get("evidence", [])],
            "icmp_state": r.get("icmp_state"), "arp_state": r.get("arp_state"), "probe_ok": r.get("probe_ok"),
            "free_chain_scans": chain.get("scans"), "free_chain_days": chain.get("days"),
            "free_chain_span_hours": chain.get("span_hours"),
        })
    summary = {s.value: 0 for s in IpStatus}
    for row in rows:
        summary[row["status"]] += 1
    return {
        "subnet_id": subnet_id, "cidr": cidr, "scan_id": rec["scan_id"], "started_at": rec["started_at"],
        "finished_at": rec["finished_at"], "adapter": rec.get("adapter"), "complete": rec["complete"],
        "arp_available": rec["arp_available"], "params_used": rec.get("params_used", {}), "stats": rec.get("stats", {}),
        "summary": summary, "total": len(rows), "note": NOTE, "rows": rows,
    }


def _cell(value: Any) -> str:
    if value is None:
        s = ""
    elif isinstance(value, (list, tuple)):
        s = ";".join(str(v) for v in value)
    else:
        s = str(value)
    if s and s[0] in "=+-@\t\r\n":
        s = "'" + s
    return s


def to_csv(report: Dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for row in report["rows"]:
        w.writerow([_cell(row[c]) for c in COLUMNS])
    return buf.getvalue()


def to_json(report: Dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2)


def export(store: Any, subnet_id: str, out_dir: str, fmt: str) -> str:
    """Ghi bao cao ra tep (nguyen tu: tep tam roi doi ten). fmt: 'csv' hoac 'json'."""
    if fmt not in ("csv", "json"):
        raise DiscoveryError("dinh dang bao cao phai la csv hoac json")
    rep = build_report(store, subnet_id)
    text = to_csv(rep) if fmt == "csv" else to_json(rep)
    safe = re.sub(r"[^A-Za-z0-9_+\-]", "_", rep["scan_id"])
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "discovery_%s.%s" % (safe, fmt))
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
