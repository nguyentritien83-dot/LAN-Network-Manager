"""Tong hop Integrated Snapshot (B4) - cac ham THUAN (khong I/O, khong doi du lieu dau vao).

Nguyen tac: chi GHEP va DEM du lieu cua B2/B2b/B3. Khong suy ra toc do/vi tri moi; UNKNOWN/CONFLICT/INSUFFICIENT_EVIDENCE
duoc giu nguyen. Moi ban ghi hop nhat mang tham chieu (refs) toi anh chup nguon. Phat hien khong nhat quan giua module
chi tao co/canh bao, KHONG sua ket qua cua module nao.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence

PLACEMENTS = ("ATTACHED", "BEHIND_UNKNOWN_BRANCH", "BEHIND_UNMANAGED_SEGMENT", "UNPLACED_SEEN_ONLY_BEHIND_LINK", "CONFLICT")

FLAG_SPEED_NOT_ATTACHED = "SPEED_ASSIGNED_BUT_TOPOLOGY_NOT_ATTACHED"
FLAG_PORT_MISMATCH = "LINKSPEED_TOPOLOGY_PORT_MISMATCH"


def freshness(observed: Optional[datetime], now: datetime, stale_after_minutes: int) -> str:
    if observed is None:
        return "NONE"
    return "STALE" if now - observed > timedelta(minutes=stale_after_minutes) else "CURRENT"


def _count(items: Sequence[Any], key) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for it in items:
        k = key(it)
        out[str(k)] = out.get(str(k), 0) + 1
    return dict(sorted(out.items()))


def _placement(ep: Dict[str, Any]) -> str:
    pl = ep.get("placements") or []
    return pl[0] if len(pl) == 1 else "CONFLICT"


def build_unified(disc: Optional[Dict[str, Any]], ls: Optional[Dict[str, Any]], tp: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Mot ban ghi cho moi IP co thong tin (khac UNKNOWN, hoac co MAC, hoac co trong Link Speed). Ghep theo IP (Link Speed)
    va theo MAC (Topology) CHI KHI IP co dung 1 MAC; khong ghep theo suy doan."""
    if not disc:
        return []
    ls_by_ip = {d["ip"]: d for d in (ls or {}).get("devices", [])}
    ep_by_mac = {e["mac"]: e for e in (tp or {}).get("endpoints", [])}
    refs = {"discovery_scan_id": disc.get("scan_id"), "linkspeed_snapshot_id": (ls or {}).get("snapshot_id"),
            "topology_snapshot_id": (tp or {}).get("snapshot_id")}
    out: List[Dict[str, Any]] = []
    for r in disc.get("rows", []):
        lsd = ls_by_ip.get(r["ip"])
        if r["status"] == "UNKNOWN" and not r["macs"] and lsd is None:
            continue
        flags: List[str] = list(r.get("flags", []))
        mac = r["macs"][0] if len(r["macs"]) == 1 else None
        top = None
        top_reason = None
        if tp is None:
            top_reason = "NO_TOPOLOGY_DATA"
        elif not r["macs"]:
            top_reason = "NO_MAC"
        elif mac is None:
            top_reason = "MULTIPLE_MACS"
        elif mac not in ep_by_mac:
            top_reason = "MAC_NOT_IN_TOPOLOGY"
        else:
            e = ep_by_mac[mac]
            s0 = (e.get("sightings") or [{}])[0]
            top = {"placement": _placement(e), "placements": list(e.get("placements") or []), "status": e["status"],
                   "confidence": e.get("confidence"), "link_id": e.get("link_id"), "switch_id": s0.get("switch_id"),
                   "port": s0.get("port"), "group_id": s0.get("group_id"), "notes": list(e.get("notes") or [])}
        spd = None
        spd_reason = None
        if ls is None:
            spd_reason = "LINKSPEED_NOT_AVAILABLE"
        elif lsd is None:
            spd_reason = "NOT_IN_LINKSPEED_SNAPSHOT"
        else:
            spd = {k: lsd.get(k) for k in ("speed_mbps", "group", "unknown_reason", "source", "attribution_kind", "observed_at",
                                           "switch_id", "switch_name", "port_name", "flags")}
        if spd and spd["speed_mbps"] is not None:
            if top is None or top["placement"] != "ATTACHED":
                flags.append(FLAG_SPEED_NOT_ATTACHED)
            else:
                sights = [s for e2 in [ep_by_mac[mac]] for s in e2.get("sightings", [])]
                ok = any(s.get("switch_id") == spd["switch_id"] and str(s.get("port", "")).lower() == str(spd["port_name"]).lower()
                         for s in sights)
                if not ok:
                    flags.append(FLAG_PORT_MISMATCH)
        out.append({"ip": r["ip"], "discovery_status": r["status"], "discovery_confidence": r["confidence"], "mac": mac,
                    "macs": list(r["macs"]), "hostnames": list(r["hostnames"]), "topology": top, "topology_reason": top_reason,
                    "link_speed": spd, "link_speed_reason": spd_reason, "flags": sorted(set(flags)), "refs": dict(refs)})
    return out


def build_summaries(disc: Optional[Dict[str, Any]], ls: Optional[Dict[str, Any]], tp: Optional[Dict[str, Any]],
                    unified: List[Dict[str, Any]]) -> Dict[str, Any]:
    rows = (disc or {}).get("rows", [])
    nodes = (tp or {}).get("nodes", [])
    links = (tp or {}).get("links", [])
    ports = (tp or {}).get("ports", [])
    eps = (tp or {}).get("endpoints", [])
    lsd = (ls or {}).get("devices", [])
    infra = [n for n in nodes if n["kind"] in ("SWITCH", "ROUTER", "INFRA_OTHER")]
    device_summary = {
        "infrastructure": _count(infra, lambda n: n["kind"]),
        "infrastructure_without_switch_data": sorted(n["node_id"] for n in infra if n.get("data_status") == "NO_SWITCH_DATA"),
        "discovered_by_lldp_not_in_inventory": sum(1 for n in nodes if n["kind"] == "DISCOVERED_DEVICE"),
        "unmanaged_segments_declared": sum(1 for n in nodes if n["kind"] == "UNMANAGED_SWITCH"),
        "unknown_branches": sum(1 for n in nodes if n["kind"] == "UNKNOWN_BRANCH"),
        "endpoints": len(eps), "unified_records": len(unified)}
    ip_summary = {
        "cidr": (disc or {}).get("cidr"), "total_ips": len(rows), "by_discovery_status": _count(rows, lambda r: r["status"]),
        "with_mac": sum(1 for r in rows if r["macs"]), "active_or_likely_without_mac": sum(
            1 for r in rows if r["status"] in ("ACTIVE", "LIKELY_IN_USE") and not r["macs"]),
        "shared_mac_flag": sum(1 for u in unified if "MAC_SHARED_BY_MULTIPLE_IPS" in u["flags"]),
        "unobserved_in_topology": _count((tp or {}).get("unobserved_endpoints", []), lambda u: u["reason"])}
    d_macs = {m for r in rows for m in r["macs"]}
    t_macs = {e["mac"] for e in eps}
    mac_summary = {"discovery_macs": len(d_macs), "topology_macs": len(t_macs), "in_both": len(d_macs & t_macs),
                   "discovery_only": len(d_macs - t_macs), "topology_only": len(t_macs - d_macs),
                   "topology_by_placement": _count(eps, _placement), "topology_by_status": _count(eps, lambda e: e["status"])}
    link_summary = {
        "topology": {"total": len(links), "by_kind": _count(links, lambda l: l["kind"]), "by_status": _count(links, lambda l: l["status"]),
                     "by_confidence": _count(links, lambda l: l["confidence"])},
        "link_speed": {"total": len(lsd), "by_group": _count(lsd, lambda d: d["group"]),
                       "with_speed": sum(1 for d in lsd if d["speed_mbps"] is not None),
                       "unknown_reasons": _count([d for d in lsd if d["speed_mbps"] is None], lambda d: d.get("unknown_reason"))}}
    port_summary = {"total": len(ports), "by_role": _count(ports, lambda p: p["role"]),
                    "by_role_status": _count(ports, lambda p: p["role_status"]),
                    "admin_port_groups": len((tp or {}).get("port_groups", [])),
                    "groups_with_lag_confirmed_by_switch": sum(1 for g in (tp or {}).get("port_groups", []) if g.get("lag_confirmed_by_switch")),
                    "conflicts": len((tp or {}).get("conflicts", []))}
    return {"device_summary": device_summary, "ip_summary": ip_summary, "mac_summary": mac_summary,
            "link_summary": link_summary, "port_summary": port_summary}


def build_quality(disc: Optional[Dict[str, Any]], ls: Optional[Dict[str, Any]], tp: Optional[Dict[str, Any]],
                  unified: List[Dict[str, Any]], now: datetime, stale_after_minutes: int, parse) -> Dict[str, Any]:
    def fr(ts: Optional[str]) -> str:
        return freshness(parse(ts) if ts else None, now, stale_after_minutes)
    links = (tp or {}).get("links", [])
    q: Dict[str, Any] = {
        "inputs": {
            "discovery": None if not disc else {"scan_id": disc.get("scan_id"), "observed_at": disc.get("finished_at"),
                                                "freshness_at_creation": fr(disc.get("finished_at")), "complete": disc.get("complete")},
            "linkspeed": None if not ls else {"snapshot_id": ls.get("snapshot_id"), "observed_at": ls.get("captured_at"),
                                              "freshness_at_creation": fr(ls.get("captured_at")),
                                              "switch_scope": ls.get("switch_scope")},
            "topology": None if not tp else {"snapshot_id": tp.get("snapshot_id"), "observed_at": tp.get("captured_at"),
                                             "freshness_at_creation": fr(tp.get("captured_at"))}},
        "unknown_speed_devices": sum(1 for u in unified if u["link_speed"] and u["link_speed"]["speed_mbps"] is None),
        "speed_not_in_linkspeed": sum(1 for u in unified if u["link_speed_reason"]),
        "endpoints_not_attached": sum(1 for u in unified if u["topology"] and u["topology"]["placement"] != "ATTACHED"),
        "insufficient_evidence_links": sum(1 for l in links if l["status"] == "INSUFFICIENT_EVIDENCE"),
        "conflict_links": sum(1 for l in links if l["status"] == "CONFLICT"),
        "topology_conflicts": len((tp or {}).get("conflicts", [])), "topology_data_gaps": len((tp or {}).get("data_gaps", [])),
        "source_problems": {"linkspeed": len((ls or {}).get("source_problems", [])), "topology": len((tp or {}).get("source_problems", []))},
        "cross_module_flags": sum(1 for u in unified if FLAG_SPEED_NOT_ATTACHED in u["flags"] or FLAG_PORT_MISMATCH in u["flags"]),
        "note": "Chat luong du lieu chi DEM; khong co diem tong hop. UNKNOWN/CONFLICT/INSUFFICIENT_EVIDENCE giu nguyen nhu module nguon."}
    return q


# =====================================================================================================================
# B4 (hoan thien): hop nhat NHIEU SUBNET dung chung switch. Ham thuan; chi GHEP/DEM, khong suy luan quan he moi.
# =====================================================================================================================
INFRA_KINDS = ("SWITCH", "ROUTER", "INFRA_OTHER")
_STRIP_NODE = ("ip", "hostnames", "discovery_status", "ips", "flags")
PLACED = ("ATTACHED", "BEHIND_UNKNOWN_BRANCH", "BEHIND_UNMANAGED_SEGMENT")
FLAG_MULTI_SUBNET = "MAC_IN_MULTIPLE_SUBNETS"
FLAG_SPEED_DIFFERS = "LINK_SPEED_DIFFERS_BETWEEN_SUBNETS"
FLAG_TOPOLOGY_DIFFERS = "TOPOLOGY_DIFFERS_BETWEEN_SUBNETS"
FLAG_STRUCTURE_DIFFERS = "TOPOLOGY_STRUCTURE_DIFFERS_BETWEEN_SUBNET_RUNS"

_TOP_KEYS = ("placement", "status", "confidence", "link_id", "switch_id", "port", "group_id")


def _structure(tp: Dict[str, Any]) -> Dict[str, Any]:
    """Phan cau truc VAT LY cua mot ban ghi Topology (khong gom phan lam giau theo subnet: ip/hostname/toc do)."""
    nodes = [{k: v for k, v in n.items() if k not in _STRIP_NODE} for n in tp["nodes"] if n["kind"] != "ENDPOINT"]
    links = [{k: v for k, v in l.items() if k != "link_speed"} for l in tp["links"]
             if l["kind"] not in ("SWITCH_TO_ENDPOINT", "INTERMEDIATE_TO_ENDPOINT")]
    ep_links = sorted((l["link_id"], l["kind"]) for l in tp["links"] if l["kind"] in ("SWITCH_TO_ENDPOINT", "INTERMEDIATE_TO_ENDPOINT"))
    eps = sorted((e["mac"], tuple(e["placements"]), e.get("link_id")) for e in tp["endpoints"])
    return {"nodes": sorted(nodes, key=lambda n: n["node_id"]), "ports": tp["ports"], "port_groups": tp["port_groups"],
            "links": sorted(links, key=lambda l: l["link_id"]), "endpoint_links": ep_links, "endpoints": eps}


def _top_view(u: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    t = u.get("topology")
    return None if t is None else {k: t.get(k) for k in _TOP_KEYS}


def build_global(subs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """subs: {subnet_id: Integrated Snapshot cua tung subnet}. Tra ve lop hop nhat toan cuc + canh bao + so loi hop nhat."""
    sids = sorted(subs)
    tps = {sid: s["topology_result"] for sid, s in subs.items() if s.get("topology_result")}
    flags_global: List[Dict[str, str]] = []

    # ---- cau truc topology dung chung
    structs = {sid: _structure(tp) for sid, tp in tps.items()}
    shared = None
    if tps:
        first = sorted(structs)[0]
        if all(structs[sid] == structs[first] for sid in structs):
            st = structs[first]
            shared = {"source_topology_snapshots": {sid: tps[sid]["snapshot_id"] for sid in sorted(tps)},
                      "nodes": st["nodes"], "ports": st["ports"], "port_groups": st["port_groups"], "links": st["links"],
                      "endpoint_link_count": len(st["endpoint_links"]), "endpoint_count": len(st["endpoints"])}
        else:
            diff = [sid for sid in sorted(structs) if structs[sid] != structs[first]]
            flags_global.append({"code": FLAG_STRUCTURE_DIFFERS, "detail": "khac nhau: %s so voi %s" % (",".join(diff), first)})

    infra_mac: Dict[str, str] = {}
    infra_nodes: Dict[str, Dict[str, Any]] = {}
    for sid, tp in tps.items():
        for n in tp["nodes"]:
            if n["kind"] in INFRA_KINDS:
                infra_nodes.setdefault(n["node_id"], n)
                for m in n.get("macs", []):
                    infra_mac[m] = n["node_id"]

    devices: Dict[str, Dict[str, Any]] = {}
    infra: Dict[str, Dict[str, Any]] = {nid: {"device_id": nid, "kind": n["kind"], "name": n["name"], "chassis_macs": list(n.get("macs", [])),
                                               "data_status": n.get("data_status"), "memberships": [], "subnets": []}
                                         for nid, n in infra_nodes.items()}
    relations: List[Dict[str, Any]] = []
    for sid in sids:
        s = subs[sid]
        cidr = s["subnet_scope"]["cidrs"][0]
        for u in s["unified_devices"]:
            ms = {"subnet_id": sid, "cidr": cidr, "ip": u["ip"], "discovery_status": u["discovery_status"],
                  "discovery_confidence": u["discovery_confidence"], "link_speed": u["link_speed"], "link_speed_reason": u["link_speed_reason"],
                  "topology_reason": u["topology_reason"], "flags": list(u["flags"]), "refs": dict(u["refs"])}
            mac = u["mac"]
            if mac is not None and mac in infra_mac:
                inf = infra[infra_mac[mac]]
                inf["memberships"].append({k: ms[k] for k in ("subnet_id", "cidr", "ip", "discovery_status", "discovery_confidence", "refs")})
                continue
            key = "mac:%s" % mac if mac is not None else "ip:%s:%s" % (sid, u["ip"])
            d = devices.setdefault(key, {"device_ref": key, "identity_kind": "MAC" if mac is not None else "IP_ONLY", "mac": mac,
                                         "macs": [], "hostnames": [], "memberships": [], "tops": [], "flags": []})
            d["macs"] = sorted(set(d["macs"]) | set(u["macs"]))
            d["hostnames"] = sorted(set(d["hostnames"]) | set(u["hostnames"]))
            d["memberships"].append(ms)
            d["tops"].append((sid, _top_view(u)))
            if mac is None:
                d["flags"].append("MULTIPLE_MACS" if u["macs"] else "NO_MAC")
    out_devices = []
    for key in sorted(devices):
        d = devices[key]
        tops = d.pop("tops")
        sub_ids = sorted({m["subnet_id"] for m in d["memberships"]})
        d["subnets"] = sub_ids
        views = [v for _, v in tops if v is not None]
        top = None
        if views:
            if all(v == views[0] for v in views):
                top = views[0]                      # (mot so subnet co the khong co ban ghi cho MAC nay; phan con lai thong nhat)
            else:
                top = {"placement": "CONFLICT", "status": "CONFLICT", "confidence": "LOW", "link_id": None, "switch_id": None,
                       "port": None, "group_id": None, "conflicting": [{"subnet_id": sid, **v} for sid, v in tops if v is not None]}
                d["flags"].append(FLAG_TOPOLOGY_DIFFERS)
        d["topology"] = top
        if len(sub_ids) > 1:
            d["flags"].append(FLAG_MULTI_SUBNET)
        spd = {(m["link_speed"]["speed_mbps"], m["link_speed"]["group"]) for m in d["memberships"] if m["link_speed"]}
        if len(spd) > 1:
            d["flags"].append(FLAG_SPEED_DIFFERS)
        d["link_speed_conflict"] = len(spd) > 1
        d["flags"] = sorted(set(d["flags"]) | {f for m in d["memberships"] for f in m["flags"]})
        for sid, v in tops:
            if v is not None:
                mm = [m for m in d["memberships"] if m["subnet_id"] == sid][0]
                relations.append({"subnet_id": sid, "ip": mm["ip"], "device_ref": key, **v})
        out_devices.append(d)
    for inf in infra.values():
        inf["subnets"] = sorted({m["subnet_id"] for m in inf["memberships"]})
    relations.sort(key=lambda r: (r["subnet_id"], r["ip"]))

    # ---- quan he nhieu-nhieu switch <-> subnet (chi tu quan he DA GAN / sau nhanh; thay phia sau lien ket khong tinh)
    sw_sub: Dict[str, set] = {}
    seen: Dict[str, set] = {}
    for r in relations:
        if r["switch_id"] is None:
            continue
        seen.setdefault(r["switch_id"], set()).add(r["subnet_id"])
        if r["placement"] in PLACED:
            sw_sub.setdefault(r["switch_id"], set()).add(r["subnet_id"])
    sub_sw: Dict[str, List[str]] = {}
    for sw, ss in sw_sub.items():
        for sid in ss:
            sub_sw.setdefault(sid, []).append(sw)
    unrelated = [sid for sid in sids if sid not in sub_sw]
    scope = {"scanned_subnets": [{"subnet_id": sid, "cidr": subs[sid]["subnet_scope"]["cidrs"][0],
                                  "snapshot_id": subs[sid]["snapshot_id"], "overall_status": subs[sid]["overall_status"]} for sid in sids],
             "topology_scope": {"switches": [{"switch_id": sw, "subnets_with_placed_devices": sorted(sw_sub.get(sw, ())),
                                              "subnets_with_any_sighting": sorted(seen.get(sw, ()))}
                                             for sw in sorted(set(sw_sub) | set(seen))],
                                "scanned_subnets_without_topology_relation": unrelated},
             "note": "subnet quet != pham vi topology lien quan; quan he chi tu bang MAC (switch) + Discovery, khong suy doan"}
    warn = []
    for d in out_devices:
        for f in (FLAG_MULTI_SUBNET, FLAG_SPEED_DIFFERS, FLAG_TOPOLOGY_DIFFERS):
            if f in d["flags"]:
                warn.append({"step": "integration", "code": f, "detail": d["device_ref"]})
    for g in flags_global:
        warn.append({"step": "integration", "code": g["code"], "detail": g["detail"]})
    issues = sum(1 for g in flags_global)                      # chi lech cau truc nguon la loi tong hop (PARTIAL)
    return {"shared_topology": shared, "global_devices": out_devices, "infrastructure_devices": sorted(infra.values(), key=lambda x: x["device_id"]),
            "relations": relations, "switch_subnets": {k: sorted(v) for k, v in sorted(sw_sub.items())},
            "subnet_switches": {k: sorted(v) for k, v in sorted(sub_sw.items())}, "scope": scope, "warnings": warn, "issues": issues}
