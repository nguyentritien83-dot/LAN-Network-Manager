"""Bao cao Topology (B3): JSON va CSV (links / ports / endpoints) tu anh chup da luu.

 - Do cu (STALE) tinh theo thoi diem XEM, theo bang chung CU NHAT cua lien ket.
 - Kiem tra cau truc anh chup (trang thai/tin cay/vai tro nam trong tap hop le); hong -> bao loi, khong hien thi du lieu sai.
 - CSV vo hieu hoa cong thuc (= + - @ tab CR LF).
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
from lnm.modules.linkspeed.models import freshness
from lnm.modules.reports.discovery_report import _cell
from lnm.modules.topology import service as SVC
from lnm.modules.topology.models import CONF_VALUES, ROLE_VALUES, STATUS_VALUES, TopologyError, TopologyParams

NOTE = ("Topology chi gom quan he CO BANG CHUNG; moi quan he ghi ro nguon, thoi diem, tin cay, trang thai. "
        "Thieu bang chung -> UNKNOWN/INSUFFICIENT_EVIDENCE (khong suy dien). Nhieu MAC, nhieu duong lien ket hay du lieu mau thuan "
        "KHONG phai bang chung loop; B3 khong danh gia loop.")
TABLES = {
    "links": ["link_id", "kind", "a_device", "a_port_name", "b_device", "b_port_name", "status", "confidence", "freshness",
              "observed_at", "evidence", "warnings", "conflicts", "members", "behind_macs", "link_speed_mbps", "info"],
    "ports": ["switch_id", "name", "label", "oper_status", "role", "role_status", "role_confidence", "vlan_mode", "lag_id", "group_id",
              "mac_count", "lldp_neighbor_count", "flags", "conflicts", "role_evidence"],
    "endpoints": ["mac", "ip", "hostnames", "placement", "status", "confidence", "link_id", "sightings", "notes"],
}
_LIST_KEYS = ("nodes", "links", "ports", "port_groups", "endpoints", "unobserved_endpoints", "data_gaps", "conflicts", "graph_notes")


def build_report(store: Any, subnet_id: str, now: datetime, params: Optional[TopologyParams] = None) -> Dict[str, Any]:
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise TopologyError("thoi diem xem phai co mui gio")
    p = params or TopologyParams()
    snaps = SVC.read_snapshots(store, subnet_id)
    if not snaps:
        raise TopologyError("chua co anh chup Topology cho '%s'" % subnet_id)
    s = snaps[-1]
    if not isinstance(s, dict) or not isinstance(s.get("snapshot_id"), str) or any(not isinstance(s.get(k), list) for k in _LIST_KEYS):
        raise TopologyError("anh chup Topology moi nhat bi hong cau truc")
    node_ids = set()
    for n in s["nodes"]:
        if not isinstance(n, dict) or not isinstance(n.get("node_id"), str):
            raise TopologyError("anh chup co nut hong cau truc")
        node_ids.add(n["node_id"])
    links: List[Dict[str, Any]] = []
    for L in s["links"]:
        if (not isinstance(L, dict) or L.get("status") not in STATUS_VALUES or L.get("confidence") not in CONF_VALUES
                or not isinstance(L.get("evidence"), list) or L.get("a_device") not in node_ids or L.get("b_device") not in node_ids):
            raise TopologyError("anh chup co lien ket hong cau truc hoac tro toi nut khong ton tai")
        if L["status"] in ("CONFIRMED", "LIKELY") and not L["evidence"]:
            raise TopologyError("lien ket %s khang dinh nhung khong co bang chung" % L.get("link_id"))
        if L["status"] == "CONFLICT" and not L.get("conflicts"):
            raise TopologyError("lien ket %s la CONFLICT nhung khong ghi mau thuan" % L.get("link_id"))
        obs = None
        times = []
        for e in L["evidence"]:
            if isinstance(e, dict) and e.get("observed_at"):
                try:
                    times.append(parse_aware(e["observed_at"]))
                except (ValueError, TypeError):
                    raise TopologyError("thoi diem bang chung khong hop le")
        if times:
            obs = min(times)
        fr = freshness(obs, now, p)
        ls = L.get("link_speed") or {}
        links.append({
            "link_id": L["link_id"], "kind": L["kind"], "a_device": L["a_device"], "a_port_name": L.get("a_port_name") or (
                "+".join(L.get("group_ports", [])) if L.get("a_group") else None),
            "b_device": L["b_device"], "b_port_name": L.get("b_port_name"), "status": L["status"], "confidence": L["confidence"],
            "freshness": fr, "observed_at": obs.isoformat() if obs else None,
            "evidence": ["%s@%s" % (e.get("kind"), e.get("source")) for e in L["evidence"]],
            "warnings": list(L.get("warnings", [])), "conflicts": [c.get("type") for c in L.get("conflicts", [])],
            "members": list(L.get("members", [])), "behind_macs": list(L.get("behind_macs", [])),
            "link_speed_mbps": ls.get("speed_mbps"), "info": list(L.get("info", [])),
        })
    ports: List[Dict[str, Any]] = []
    for q in s["ports"]:
        if not isinstance(q, dict) or q.get("role") not in ROLE_VALUES or q.get("role_status") not in STATUS_VALUES \
                or q.get("role_confidence") not in CONF_VALUES:
            raise TopologyError("anh chup co cong hong cau truc")
        if q["role"] != "UNKNOWN" and q["role_status"] not in ("CONFIRMED", "LIKELY"):
            raise TopologyError("cong %s co vai tro %s nhung trang thai %s" % (q.get("name"), q["role"], q["role_status"]))
        if q["role"] != "UNKNOWN" and not q.get("role_evidence"):
            raise TopologyError("cong %s co vai tro %s nhung khong co bang chung" % (q.get("name"), q["role"]))
        ports.append({k: q.get(k) for k in TABLES["ports"] if k not in ("conflicts", "role_evidence")} | {
            "conflicts": [c.get("type") for c in q.get("conflicts", [])],
            "role_evidence": [e.get("kind") for e in q.get("role_evidence", [])]})
    eps = []
    for e in s["endpoints"]:
        node = next((n for n in s["nodes"] if n["node_id"] == e.get("node_id")), {})
        eps.append({"mac": e["mac"], "ip": node.get("ip"), "hostnames": list(node.get("hostnames", [])),
                    "placement": ",".join(sorted(set(e.get("placements", [])))), "status": e.get("status"),
                    "confidence": e.get("confidence"), "link_id": e.get("link_id"),
                    "sightings": ["%s/%s" % (x.get("switch_id"), x.get("port")) for x in e.get("sightings", []) if x],
                    "notes": list(e.get("notes", []))})
    by_status: Dict[str, int] = {k: 0 for k in sorted(STATUS_VALUES)}
    by_kind: Dict[str, int] = {}
    for L in links:
        by_status[L["status"]] += 1
        by_kind[L["kind"]] = by_kind.get(L["kind"], 0) + 1
    by_role: Dict[str, int] = {k: 0 for k in sorted(ROLE_VALUES)}
    for q in ports:
        by_role[q["role"]] += 1
    return {"subnet_id": subnet_id, "snapshot_id": s["snapshot_id"], "captured_at": s.get("captured_at"), "viewed_at": now.isoformat(),
            "stale_after_minutes": p.stale_after_minutes, "collector": s.get("collector"),
            "discovery_scan_id": s.get("discovery_scan_id"), "linkspeed_snapshot_id": s.get("linkspeed_snapshot_id"),
            "source_problems": list(s.get("source_problems", [])), "note": NOTE,
            "summary": {"nodes": len(s["nodes"]), "links": len(links), "links_by_status": by_status, "links_by_kind": by_kind,
                        "links_stale": sum(1 for x in links if x["freshness"] == "STALE"), "ports": len(ports), "ports_by_role": by_role,
                        "endpoints": len(eps), "unobserved_endpoints": len(s["unobserved_endpoints"]),
                        "conflicts": len(s["conflicts"]), "data_gaps": len(s["data_gaps"])},
            "nodes": s["nodes"], "links": links, "ports": ports, "port_groups": s["port_groups"], "endpoints": eps,
            "unobserved_endpoints": s["unobserved_endpoints"], "data_gaps": s["data_gaps"], "conflicts": s["conflicts"],
            "graph_notes": s["graph_notes"], "loop_assessment": s.get("loop_assessment")}


def to_csv(report: Dict[str, Any], table: str) -> str:
    if table not in TABLES:
        raise TopologyError("bang khong hop le: %s" % table)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    cols = TABLES[table]
    w.writerow(cols)
    for r in report[table]:
        w.writerow([_cell(r.get(c)) for c in cols])
    return buf.getvalue()


def to_json(report: Dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2)


def export(store: Any, subnet_id: str, now: datetime, out_dir: str, fmt: str, params: Optional[TopologyParams] = None) -> List[str]:
    """fmt: 'json' (1 tep) hoac 'csv' (3 tep: links, ports, endpoints). Ghi nguyen tu; tra danh sach duong dan."""
    if fmt not in ("csv", "json"):
        raise TopologyError("dinh dang bao cao phai la csv hoac json")
    rep = build_report(store, subnet_id, now, params)
    safe = re.sub(r"[^A-Za-z0-9_+\-]", "_", rep["snapshot_id"])
    jobs = [("json", to_json(rep))] if fmt == "json" else [(t, to_csv(rep, t)) for t in TABLES]
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for tag, text in jobs:
        path = os.path.join(out_dir, "topology_%s.%s" % (safe, "json") if tag == "json" else "topology_%s_%s.csv" % (safe, tag))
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
        paths.append(path)
    return paths
