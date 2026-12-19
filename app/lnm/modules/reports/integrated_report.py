"""Bao cao tong hop (B4) tu Integrated Snapshot da luu: JSON va CSV (devices / steps / issues).

 - Doc theo snapshot_id hoac ban moi nhat. KIEM TRA cau truc va tinh nhat quan (truy vet duoc ve ket qua module nguon);
   hong -> bao loi, khong hien thi du lieu sai.
 - Do cu (freshness) cua tung module tinh theo thoi diem XEM.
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
from lnm.modules.integration import orchestrator as ORC
from lnm.modules.integration.models import (MODULE_STATUS_KEYS, MULTI_SCHEMA_VERSION, OVERALL_VALUES, STEP_VALUES, STEPS, SUBNET_RUN_VALUES,
                                            SUPPORTED_SCHEMAS, IntegrationError, IntegrationParams, multi_overall_from, overall_from)
from lnm.modules.integration.summaries import FLAG_STRUCTURE_DIFFERS, PLACED, PLACEMENTS, freshness
from lnm.modules.reports.discovery_report import _cell

NOTE = ("Bao cao tong hop: ghep ket qua Discovery (B2), Link Speed (B2b), Topology (B3). UNKNOWN/CONFLICT/INSUFFICIENT_EVIDENCE giu nguyen; "
        "khong suy ra toc do tu IP/ping/ARP/MAC; Link Speed khac Traffic Usage; khong co ket luan Network Loop (NOT_EVALUATED).")

TABLES = {
    "devices": ["ip", "discovery_status", "discovery_confidence", "mac", "macs", "hostnames", "topology_placement", "topology_status",
                "topology_confidence", "topology_switch", "topology_port", "topology_group", "topology_reason", "speed_mbps",
                "speed_group", "speed_unknown_reason", "speed_source", "speed_observed_at", "link_speed_reason", "flags"],
    "steps": ["step", "status", "reason", "record_id", "observed_at", "freshness"],
    "issues": ["kind", "step", "code", "detail"],
}
_REQ = ("schema_version", "snapshot_id", "created_at", "subnet_scope", "discovery_result", "linkspeed_result", "topology_result",
        "unified_devices", "device_summary", "ip_summary", "mac_summary", "link_summary", "port_summary", "warnings", "errors",
        "data_quality", "module_status", "overall_status", "loop_assessment")
_RESULT_ID = {"discovery": "scan_id", "linkspeed": "snapshot_id", "topology": "snapshot_id"}
_RESULT_KEY = {"discovery": "discovery_result", "linkspeed": "linkspeed_result", "topology": "topology_result"}
_OBS = {"discovery": "finished_at", "linkspeed": "captured_at", "topology": "captured_at"}


def _bad(msg: str) -> IntegrationError:
    return IntegrationError("Integrated Snapshot hong: " + msg)


def validate(snap: Any) -> None:
    if not isinstance(snap, dict) or any(k not in snap for k in _REQ):
        raise _bad("thieu truong bat buoc")
    if snap["schema_version"] not in SUPPORTED_SCHEMAS:
        raise _bad("schema_version khong ho tro: %r" % (snap["schema_version"],))
    for k in ("snapshot_id", "created_at"):
        if not isinstance(snap[k], str) or not snap[k]:
            raise _bad(k)
    try:
        parse_aware(snap["created_at"])
    except (ValueError, TypeError):
        raise _bad("created_at khong hop le")
    ms = snap["module_status"]
    if not isinstance(ms, dict) or set(ms) != set(MODULE_STATUS_KEYS):
        raise _bad("module_status sai tap khoa")
    for k, v in ms.items():
        if not isinstance(v, dict) or v.get("status") not in STEP_VALUES:
            raise _bad("module_status.%s.status khong hop le" % k)
    if snap["overall_status"] not in OVERALL_VALUES or snap["overall_status"] != overall_from({k: ms[k]["status"] for k in MODULE_STATUS_KEYS}):
        raise _bad("overall_status khong khop module_status")
    for k in ("warnings", "errors", "unified_devices"):
        if not isinstance(snap[k], list) or any(not isinstance(x, dict) for x in snap[k]):
            raise _bad(k + " phai la danh sach doi tuong")
    for st in STEPS:
        res = snap[_RESULT_KEY[st]]
        s = ms[st]["status"]
        if s in ("SUCCESS", "PARTIAL"):
            if not isinstance(res, dict) or not isinstance(res.get(_RESULT_ID[st]), str) or res.get("module") != st:
                raise _bad("%s co trang thai %s nhung thieu ket qua" % (st, s))
            if ms[st].get("record_id") != res[_RESULT_ID[st]]:
                raise _bad("%s: record_id khong khop ket qua" % st)
            if s == "PARTIAL" and not ms[st].get("reason"):
                raise _bad("%s PARTIAL nhung khong co ly do" % st)
        else:
            if res is not None:
                raise _bad("%s %s nhung co ket qua" % (st, s))
            if not ms[st].get("reason"):
                raise _bad("%s %s nhung khong co ly do" % (st, s))
            if s == "FAILED" and not any(e.get("step") == st for e in snap["errors"]):
                raise _bad("%s FAILED nhung khong co loi ghi nhan" % st)
    la = snap["loop_assessment"]
    if not isinstance(la, dict) or la.get("state") != "NOT_EVALUATED":
        raise _bad("loop_assessment phai la NOT_EVALUATED o B4")
    disc, ls, tp = snap["discovery_result"], snap["linkspeed_result"], snap["topology_result"]
    if snap["schema_version"] == "1.1":
        si = snap.get("source_ids")
        if not isinstance(si, dict) or si.get("pinned") is not True or not isinstance(si.get("topology_inputs"), dict):
            raise _bad("source_ids thieu hoac khong ghim nguon")
        d_id, l_id, t_id = (disc["scan_id"] if disc else None), (ls["snapshot_id"] if ls else None), (tp["snapshot_id"] if tp else None)
        if (si.get("discovery_scan_id"), si.get("linkspeed_snapshot_id"), si.get("topology_snapshot_id")) != (d_id, l_id, t_id):
            raise _bad("source_ids khong khop ket qua module")
        ti = si["topology_inputs"]
        if tp:
            if tp.get("discovery_scan_id") != d_id or tp.get("linkspeed_snapshot_id") != l_id or ti != {
                    "discovery_scan_id": d_id, "linkspeed_snapshot_id": l_id}:
                raise _bad("Topology khong dung nguon cua lan chay (ghim bi pha)")
        elif ti != {"discovery_scan_id": None, "linkspeed_snapshot_id": None}:
            raise _bad("topology_inputs phai rong khi khong co ket qua Topology")
    ips = {r["ip"] for r in disc["rows"]} if disc else set()
    ls_by = {d["ip"]: d for d in ls["devices"]} if ls else {}
    link_ids = {l["link_id"] for l in tp["links"]} if tp else set()
    for u in snap["unified_devices"]:
        if not isinstance(u.get("ip"), str) or u["ip"] not in ips:
            raise _bad("ban ghi hop nhat khong truy vet duoc ve Discovery")
        spd = u.get("link_speed")
        if spd is not None:
            src = ls_by.get(u["ip"])
            if src is None or src["speed_mbps"] != spd.get("speed_mbps") or src["group"] != spd.get("group"):
                raise _bad("toc do %s khong khop Link Speed nguon" % u["ip"])
            if (spd["speed_mbps"] is None) != (spd["group"] == "UNKNOWN") or (spd["speed_mbps"] is None and not spd.get("unknown_reason")):
                raise _bad("toc do/nhom/ly do Unknown khong nhat quan: %s" % u["ip"])
        t = u.get("topology")
        if t is not None:
            if t.get("placement") not in PLACEMENTS or (t.get("link_id") is not None and t["link_id"] not in link_ids):
                raise _bad("vi tri topology khong truy vet duoc: %s" % u["ip"])
            if t["placement"] != "ATTACHED" and t.get("status") in ("CONFIRMED",):
                raise _bad("dau cuoi khong gan nhung status CONFIRMED: %s" % u["ip"])
    for it in snap["warnings"]:
        if not all(isinstance(it.get(k), str) for k in ("step", "code", "detail")):
            raise _bad("canh bao sai cau truc")
    for it in snap["errors"]:
        if not all(isinstance(it.get(k), str) for k in ("step", "type", "message")):
            raise _bad("loi sai cau truc")


def build_report(store: Any, subnet_id: str, now: datetime, snapshot_id: Optional[str] = None,
                 params: Optional[IntegrationParams] = None) -> Dict[str, Any]:
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise IntegrationError("thoi diem xem phai co mui gio")
    p = params or IntegrationParams()
    snaps = ORC.read_snapshots(store, subnet_id)
    if snapshot_id is None:
        if not snaps:
            raise IntegrationError("chua co Integrated Snapshot cho '%s'" % subnet_id)
        snap = snaps[-1]
    else:
        found = [s for s in snaps if isinstance(s, dict) and s.get("snapshot_id") == snapshot_id]
        if not found:
            raise IntegrationError("khong tim thay Integrated Snapshot '%s'" % snapshot_id)
        snap = found[0]
    validate(snap)
    steps: List[Dict[str, Any]] = []
    for k in MODULE_STATUS_KEYS:
        v = snap["module_status"][k]
        obs = v.get("observed_at")
        steps.append({"step": k, "status": v["status"], "reason": v.get("reason"), "record_id": v.get("record_id"), "observed_at": obs,
                      "freshness": freshness(parse_aware(obs), now, p.stale_after_minutes) if obs else "NONE"})
    devices = []
    for u in snap["unified_devices"]:
        t, s = u.get("topology") or {}, u.get("link_speed") or {}
        devices.append({"ip": u["ip"], "discovery_status": u["discovery_status"], "discovery_confidence": u.get("discovery_confidence"),
                        "mac": u.get("mac"), "macs": u.get("macs", []), "hostnames": u.get("hostnames", []),
                        "topology_placement": t.get("placement"), "topology_status": t.get("status"), "topology_confidence": t.get("confidence"),
                        "topology_switch": t.get("switch_id"), "topology_port": t.get("port"), "topology_group": t.get("group_id"),
                        "topology_reason": u.get("topology_reason"), "speed_mbps": s.get("speed_mbps"), "speed_group": s.get("group"),
                        "speed_unknown_reason": s.get("unknown_reason"), "speed_source": s.get("source"),
                        "speed_observed_at": s.get("observed_at"), "link_speed_reason": u.get("link_speed_reason"),
                        "flags": u.get("flags", [])})
    issues = ([{"kind": "WARNING", "step": w["step"], "code": w["code"], "detail": w["detail"]} for w in snap["warnings"]]
              + [{"kind": "ERROR", "step": e["step"], "code": e["type"], "detail": e["message"]} for e in snap["errors"]])
    return {"snapshot_id": snap["snapshot_id"], "subnet_id": subnet_id, "schema_version": snap["schema_version"],
            "created_at": snap["created_at"], "viewed_at": now.isoformat(), "stale_after_minutes": p.stale_after_minutes,
            "subnet_scope": snap["subnet_scope"], "overall_status": snap["overall_status"], "loop_assessment": snap["loop_assessment"],
            "steps": steps, "device_summary": snap["device_summary"], "ip_summary": snap["ip_summary"], "mac_summary": snap["mac_summary"],
            "link_summary": snap["link_summary"], "port_summary": snap["port_summary"], "data_quality": snap["data_quality"],
            "devices": devices, "issues": issues, "note": NOTE}


def to_csv(report: Dict[str, Any], table: str) -> str:
    if table not in TABLES:
        raise IntegrationError("bang khong hop le: %s" % table)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    cols = TABLES[table]
    w.writerow(cols)
    for r in report[table]:
        w.writerow([_cell(r.get(c)) for c in cols])
    return buf.getvalue()


def to_json(report: Dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2)


def export(store: Any, subnet_id: str, now: datetime, out_dir: str, fmt: str, snapshot_id: Optional[str] = None,
           params: Optional[IntegrationParams] = None) -> List[str]:
    if fmt not in ("csv", "json"):
        raise IntegrationError("dinh dang bao cao phai la csv hoac json")
    rep = build_report(store, subnet_id, now, snapshot_id, params)
    safe = re.sub(r"[^A-Za-z0-9_+\-]", "_", rep["snapshot_id"])
    jobs = [("json", to_json(rep))] if fmt == "json" else [(t, to_csv(rep, t)) for t in TABLES]
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for tag, text in jobs:
        path = os.path.join(out_dir, "integrated_%s.json" % safe if tag == "json" else "integrated_%s_%s.csv" % (safe, tag))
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


# =====================================================================================================================
# Bao cao NHIEU SUBNET (B4 hoan thien)
# =====================================================================================================================
MULTI_TABLES = {
    "devices": ["device_ref", "identity_kind", "mac", "hostnames", "subnets", "memberships", "topology_placement", "topology_status",
                "topology_switch", "topology_port", "topology_group", "link_speeds", "link_speed_conflict", "flags"],
    "relations": ["subnet_id", "ip", "device_ref", "switch_id", "port", "group_id", "placement", "status", "confidence", "link_id"],
    "subnets": ["subnet_id", "cidr", "run_status", "snapshot_id", "overall_status", "discovery", "linkspeed", "topology", "reason"],
    "issues": ["kind", "step", "code", "detail"],
}
_MREQ = ("schema_version", "kind", "snapshot_id", "created_at", "subnet_scope", "subnet_results", "shared_topology", "global_devices",
         "infrastructure_devices", "relations", "switch_subnets", "subnet_switches", "summary", "loop_assessment", "warnings", "errors",
         "overall_status")


def _load_sub(store: Any, sid: str, snapshot_id: str) -> Dict[str, Any]:
    for s in ORC.read_snapshots(store, sid):
        if isinstance(s, dict) and s.get("snapshot_id") == snapshot_id:
            validate(s)
            return s
    raise _bad("khong tim thay anh chup tung subnet %s trong kho %s" % (snapshot_id, sid))


def validate_multi(store: Any, snap: Any) -> Dict[str, Dict[str, Any]]:
    """Kiem tra Integrated Snapshot nhieu subnet va truy vet ve anh chup tung subnet. Tra ve {subnet_id: anh chup con}."""
    if not isinstance(snap, dict) or any(k not in snap for k in _MREQ):
        raise _bad("(nhieu subnet) thieu truong bat buoc")
    if snap["schema_version"] != MULTI_SCHEMA_VERSION or snap["kind"] != "MULTI_SUBNET":
        raise _bad("(nhieu subnet) schema/kind khong ho tro")
    try:
        parse_aware(snap["created_at"])
    except (ValueError, TypeError):
        raise _bad("(nhieu subnet) created_at khong hop le")
    la = snap["loop_assessment"]
    if not isinstance(la, dict) or la.get("state") != "NOT_EVALUATED":
        raise _bad("loop_assessment phai la NOT_EVALUATED")
    entries = snap["subnet_results"]
    for k in ("subnet_results", "global_devices", "infrastructure_devices", "relations", "warnings", "errors"):
        if not isinstance(snap[k], list) or any(not isinstance(x, dict) for x in snap[k]):
            raise _bad("(nhieu subnet) %s phai la danh sach doi tuong" % k)
    req = snap["subnet_scope"].get("requested_subnet_ids") if isinstance(snap["subnet_scope"], dict) else None
    if not isinstance(req, list) or [e.get("subnet_id") for e in entries] != req or len(set(req)) != len(req):
        raise _bad("(nhieu subnet) subnet_results khong khop danh sach yeu cau")
    subs: Dict[str, Dict[str, Any]] = {}
    for e in entries:
        if e.get("run_status") not in SUBNET_RUN_VALUES:
            raise _bad("run_status khong hop le")
        if e["run_status"] == "RUN":
            sub = _load_sub(store, e["subnet_id"], e.get("snapshot_id"))
            if e.get("overall_status") != sub["overall_status"] or e.get("source_ids") != sub.get("source_ids"):
                raise _bad("ket qua subnet %s khong khop anh chup con" % e["subnet_id"])
            subs[e["subnet_id"]] = sub
        else:
            if e.get("snapshot_id") is not None or e.get("overall_status") is not None or not e.get("reason"):
                raise _bad("subnet %s khong chay nhung co ket qua hoac thieu ly do" % e["subnet_id"])
            if not any(x.get("step") == "subnet:" + e["subnet_id"] for x in snap["errors"]):
                raise _bad("subnet %s khong chay nhung khong co loi ghi nhan" % e["subnet_id"])
    n_struct = sum(1 for w in snap["warnings"] if w.get("code") == FLAG_STRUCTURE_DIFFERS)
    if snap["overall_status"] not in OVERALL_VALUES or snap["overall_status"] != multi_overall_from(
            [e["overall_status"] for e in entries], n_struct):
        raise _bad("overall_status khong khop ket qua tung subnet")
    # ---- danh tinh thiet bi: duy nhat, truy vet duoc, khong mat ban ghi
    keys, macs, seen_ip = set(), set(), set()
    infra_macs = {m for i in snap["infrastructure_devices"] for m in i.get("chassis_macs", [])}
    total_memberships = 0
    for d in snap["global_devices"]:
        if d.get("device_ref") in keys:
            raise _bad("device_ref trung: %s" % d.get("device_ref"))
        keys.add(d["device_ref"])
        if d.get("mac") is not None:
            if d["mac"] in macs or d["mac"] in infra_macs or d["device_ref"] != "mac:%s" % d["mac"]:
                raise _bad("MAC %s bi nhan ban thanh nhieu thiet bi / sai danh tinh" % d["mac"])
            macs.add(d["mac"])
        if sorted({m["subnet_id"] for m in d["memberships"]}) != d.get("subnets"):
            raise _bad("subnets cua %s khong khop memberships" % d["device_ref"])
        for m in d["memberships"]:
            sub = subs.get(m["subnet_id"])
            src = None if sub is None else [u for u in sub["unified_devices"] if u["ip"] == m["ip"]]
            if not src or (m["subnet_id"], m["ip"]) in seen_ip:
                raise _bad("membership %s@%s khong truy vet duoc / trung" % (m.get("ip"), m.get("subnet_id")))
            u = src[0]
            if (u["discovery_status"], u["link_speed"], u["mac"]) != (m["discovery_status"], m["link_speed"], d.get("mac")):
                raise _bad("membership %s@%s khong khop anh chup con" % (m["ip"], m["subnet_id"]))
            seen_ip.add((m["subnet_id"], m["ip"]))
            total_memberships += 1
    for i in snap["infrastructure_devices"]:
        for m in i["memberships"]:
            if (m["subnet_id"], m["ip"]) in seen_ip or m["subnet_id"] not in subs:
                raise _bad("membership ha tang trung/khong truy vet duoc")
            seen_ip.add((m["subnet_id"], m["ip"]))
            total_memberships += 1
    if total_memberships != sum(len(s["unified_devices"]) for s in subs.values()):
        raise _bad("mat hoac them ban ghi thiet bi so voi anh chup tung subnet")
    # ---- quan he nhieu-nhieu
    sw_sub: Dict[str, set] = {}
    for r in snap["relations"]:
        if r.get("device_ref") not in keys or r.get("subnet_id") not in subs:
            raise _bad("quan he khong truy vet duoc ve thiet bi/subnet")
        tp = subs[r["subnet_id"]]["topology_result"]
        if tp is None or (r.get("link_id") is not None and r["link_id"] not in {l["link_id"] for l in tp["links"]}):
            raise _bad("quan he tro toi lien ket khong ton tai")
        if r["placement"] not in PLACEMENTS:
            raise _bad("placement khong hop le")
        if r.get("switch_id") is not None and r["placement"] in PLACED:
            sw_sub.setdefault(r["switch_id"], set()).add(r["subnet_id"])
    if snap["switch_subnets"] != {k: sorted(v) for k, v in sorted(sw_sub.items())}:
        raise _bad("switch_subnets khong suy ra duoc tu relations")
    inv: Dict[str, List[str]] = {}
    for sw, ss in snap["switch_subnets"].items():
        for sid in ss:
            inv.setdefault(sid, []).append(sw)
    if snap["subnet_switches"] != {k: sorted(v) for k, v in sorted(inv.items())}:
        raise _bad("subnet_switches khong khop switch_subnets")
    # ---- topology dung chung
    tp_ids = {sid: s["topology_result"]["snapshot_id"] for sid, s in subs.items() if s["topology_result"]}
    sh = snap["shared_topology"]
    if sh is not None:
        if sh.get("source_topology_snapshots") != tp_ids:
            raise _bad("shared_topology khong khop anh chup Topology cua cac subnet")
    elif tp_ids and n_struct == 0:
        raise _bad("shared_topology rong nhung khong co canh bao lech cau truc")
    sm = snap["summary"]
    if (sm.get("global_devices"), sm.get("subnets_run"), sm.get("subnets_requested"), sm.get("relations")) != (
            len(snap["global_devices"]), len(subs), len(entries), len(snap["relations"])):
        raise _bad("summary khong khop du lieu")
    return subs


def build_multi_report(store: Any, now: datetime, snapshot_id: Optional[str] = None,
                       params: Optional[IntegrationParams] = None) -> Dict[str, Any]:
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise IntegrationError("thoi diem xem phai co mui gio")
    p = params or IntegrationParams()
    snaps = ORC.read_multi_snapshots(store)
    if snapshot_id is None:
        if not snaps:
            raise IntegrationError("chua co Integrated Snapshot nhieu subnet")
        snap = snaps[-1]
    else:
        found = [s for s in snaps if isinstance(s, dict) and s.get("snapshot_id") == snapshot_id]
        if not found:
            raise IntegrationError("khong tim thay Integrated Snapshot nhieu subnet '%s'" % snapshot_id)
        snap = found[0]
    subs = validate_multi(store, snap)
    subnets = []
    for e in snap["subnet_results"]:
        ms = e.get("module_status") or {}
        row = {"subnet_id": e["subnet_id"], "cidr": e.get("cidr"), "run_status": e["run_status"], "snapshot_id": e.get("snapshot_id"),
               "overall_status": e.get("overall_status"), "discovery": ms.get("discovery"), "linkspeed": ms.get("linkspeed"),
               "topology": ms.get("topology"), "reason": e.get("reason")}
        if e["subnet_id"] in subs:
            row["steps"] = [{"step": k, "status": v["status"], "record_id": v.get("record_id"),
                             "freshness": freshness(parse_aware(v["observed_at"]), now, p.stale_after_minutes) if v.get("observed_at") else "NONE"}
                            for k, v in subs[e["subnet_id"]]["module_status"].items()]
        subnets.append(row)
    devices = []
    for d in snap["global_devices"]:
        t = d.get("topology") or {}
        devices.append({"device_ref": d["device_ref"], "identity_kind": d["identity_kind"], "mac": d.get("mac"), "hostnames": d["hostnames"],
                        "subnets": d["subnets"], "memberships": ["%s@%s" % (m["ip"], m["subnet_id"]) for m in d["memberships"]],
                        "topology_placement": t.get("placement"), "topology_status": t.get("status"), "topology_switch": t.get("switch_id"),
                        "topology_port": t.get("port"), "topology_group": t.get("group_id"),
                        "link_speeds": ["%s:%s/%s" % (m["subnet_id"], m["link_speed"]["speed_mbps"], m["link_speed"]["group"])
                                        for m in d["memberships"] if m["link_speed"]],
                        "link_speed_conflict": d["link_speed_conflict"], "flags": d["flags"]})
    issues = ([{"kind": "WARNING", "step": w["step"], "code": w["code"], "detail": w["detail"]} for w in snap["warnings"]]
              + [{"kind": "ERROR", "step": e["step"], "code": e["type"], "detail": e["message"]} for e in snap["errors"]])
    return {"snapshot_id": snap["snapshot_id"], "schema_version": snap["schema_version"], "created_at": snap["created_at"],
            "viewed_at": now.isoformat(), "stale_after_minutes": p.stale_after_minutes, "overall_status": snap["overall_status"],
            "subnet_scope": snap["subnet_scope"], "summary": snap["summary"], "loop_assessment": snap["loop_assessment"],
            "subnets": subnets, "devices": devices, "relations": snap["relations"], "infrastructure": snap["infrastructure_devices"],
            "switch_subnets": snap["switch_subnets"], "subnet_switches": snap["subnet_switches"], "shared_topology_available":
            snap["shared_topology"] is not None, "issues": issues, "note": NOTE}


def to_multi_csv(report: Dict[str, Any], table: str) -> str:
    if table not in MULTI_TABLES:
        raise IntegrationError("bang khong hop le: %s" % table)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    cols = MULTI_TABLES[table]
    w.writerow(cols)
    for r in report[table]:
        w.writerow([_cell(r.get(c)) for c in cols])
    return buf.getvalue()


def export_multi(store: Any, now: datetime, out_dir: str, fmt: str, snapshot_id: Optional[str] = None,
                 params: Optional[IntegrationParams] = None) -> List[str]:
    if fmt not in ("csv", "json"):
        raise IntegrationError("dinh dang bao cao phai la csv hoac json")
    rep = build_multi_report(store, now, snapshot_id, params)
    safe = re.sub(r"[^A-Za-z0-9_+\-]", "_", rep["snapshot_id"])
    jobs = [("json", to_json(rep))] if fmt == "json" else [(t, to_multi_csv(rep, t)) for t in MULTI_TABLES]
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for tag, text in jobs:
        path = os.path.join(out_dir, "integrated_%s.json" % safe if tag == "json" else "integrated_%s_%s.csv" % (safe, tag))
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
