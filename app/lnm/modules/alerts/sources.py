"""B8: dich ket qua Discovery / Topology / su kien MAC sang canh bao. HAM THUAN, khong I/O.
Quy tac: NOT_EVALUATED cua loop KHONG sinh canh bao loop; thieu du lieu sinh EVIDENCE_INSUFFICIENT (khong phai mat ket noi)."""
from typing import Any, Dict, Iterable, List, Mapping

from .center import AlertCenter


def from_discovery_rows(center: AlertCenter, rows: Iterable[Mapping[str, Any]], subnet_id: str, ts: str) -> List[str]:
    ids: List[str] = []
    for r in rows:
        if r.get("conflict") or "IP_CONFLICT" in (r.get("flags") or []):
            aid, _ = center.raise_alert("IP_CONFLICT", "%s|%s" % (subnet_id, r["ip"]), "discovery",
                                        [{"kind": "ip_multi_mac", "ip": r["ip"], "macs": sorted(r.get("macs") or []),
                                          "status": r.get("status")}], ts)
            ids.append(aid)
    return ids


def from_topology(center: AlertCenter, topo: Mapping[str, Any], subnet_id: str, ts: str) -> List[str]:
    ids: List[str] = []
    for c in topo.get("conflicts") or []:
        aid, _ = center.raise_alert("TOPOLOGY_CONFLICT", "%s|%s|%s" % (subnet_id, c.get("type"), c.get("switch_id", c.get("detail", ""))),
                                    "topology", [{"kind": "topology_conflict", "conflict": c}], ts)
        ids.append(aid)
    for g in topo.get("data_gaps") or []:
        aid, _ = center.raise_alert("EVIDENCE_INSUFFICIENT", "%s|%s|%s" % (subnet_id, g.get("switch_id"), g.get("source")),
                                    "topology", [{"kind": "data_gap", "gap": g}], ts)
        ids.append(aid)
    if (topo.get("loop_assessment") or {}).get("state") == "LOOP_CONFIRMED":
        aid, _ = center.raise_alert("LOOP_CONFIRMED", subnet_id, "topology",
                                    [{"kind": "loop_assessment", "assessment": topo["loop_assessment"]}], ts)
        ids.append(aid)
    return ids


def from_mac_events(center: AlertCenter, events: Iterable[Mapping[str, Any]], ts: str) -> List[str]:
    ids: List[str] = []
    for e in events:
        subject = "%s|%s" % (e["mac"], ",".join(e["ports"]) if e["type"] == "MAC_CONFLICT" else "%s>%s" % (e["from"], e["to"]))
        aid, _ = center.raise_alert(e["type"], subject, "topology", [{"kind": "mac_event", "event": dict(e)}], ts)
        ids.append(aid)
    return ids
