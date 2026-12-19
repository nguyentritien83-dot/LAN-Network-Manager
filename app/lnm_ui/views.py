"""LNM B6 - ham THUẦN biến Integrated Snapshot (B4) thành dữ liệu hiển thị. Không suy diễn thêm: chỉ trình bày lại, gắn nhãn và giải thích mã có sẵn."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

IP_STATUSES = ("ACTIVE", "LIKELY_IN_USE", "POSSIBLY_FREE", "UNKNOWN", "EXCLUDED")
STATUS_LABEL = {
    "ACTIVE": "ACTIVE – đang hoạt động (có phản hồi/ARP)",
    "LIKELY_IN_USE": "LIKELY_IN_USE – nhiều khả năng đang dùng",
    "POSSIBLY_FREE": "POSSIBLY_FREE – CÓ THỂ trống (chưa xác nhận)",
    "UNKNOWN": "UNKNOWN – chưa đủ bằng chứng",
    "EXCLUDED": "EXCLUDED – loại trừ khỏi quét",
}
REASON_TEXT = {
    "insufficient_history": "Chưa đủ lịch sử quét để kết luận (không suy ra IP trống).",
    "scan_incomplete": "Lần quét không đầy đủ nên không kết luận.",
    "probe_error": "Lỗi khi dò IP này nên không kết luận.",
    "arp_unavailable": "Không có ARP nên độ tin cậy thấp hơn.",
}
LINKSPEED_REASON = {
    "NO_MAC": "Không có MAC cho IP này nên không gán được cổng switch.",
    "MAC_NOT_FOUND": "Không thấy MAC trong bảng MAC của switch đã đọc.",
    "MAC_TABLE_NOT_READ": "Chưa đọc được bảng MAC của switch.",
    "PARTIAL_SWITCH_COVERAGE": "Chỉ đọc được một phần switch nên không kết luận.",
    "PORT_MULTI_MAC": "Cổng có nhiều MAC (có thể là switch/AP phía sau): không gán tốc độ cổng cho một thiết bị.",
    "PORT_ROLE_UPLINK": "Cổng thuộc vai trò uplink: tốc độ là của đường nối, không phải của thiết bị đầu cuối.",
    "PORT_ROLE_TRUNK": "Cổng trunk: không gán tốc độ cho thiết bị đầu cuối.",
    "PORT_ROLE_LAG": "Cổng thuộc LAG: không gán tốc độ cổng đơn lẻ.",
    "PORT_ROLE_UNKNOWN": "Chưa xác định vai trò cổng nên không gán tốc độ.",
    "PORT_NOT_UP": "Cổng không ở trạng thái up.",
    "MAC_ON_MULTIPLE_PORTS": "MAC xuất hiện trên nhiều cổng.",
    "SPEED_UNAVAILABLE": "Switch không cung cấp tốc độ cổng.",
    "SPEED_INVALID": "Giá trị tốc độ không hợp lệ.",
    "SPEED_FIELDS_DISAGREE": "Các trường tốc độ mâu thuẫn nhau.",
    "SOURCES_DISAGREE": "Các nguồn mâu thuẫn nhau.",
    "IP_CONFLICT_MULTI_MAC": "IP gắn với nhiều MAC.",
    "NO_SWITCH_DATA": "Không có dữ liệu switch.",
    "AGENT_ONLY": "Chỉ có dữ liệu Agent (không dùng ở B6).",
    "STALE": "Dữ liệu đã cũ.",
}
ALERT_TEXT = {
    "INPUT_STALE_AT_CREATION": ("WARNING", "Dữ liệu đầu vào cũ hơn ngưỡng tại thời điểm tạo snapshot (fixture có mốc thời gian cũ). Trạng thái không bị đổi, chỉ cảnh báo."),
    "DISCOVERY_INCOMPLETE": ("WARNING", "Lần quét Discovery không đầy đủ."),
    "DISCOVERY_TIME_IN_FUTURE": ("WARNING", "Mốc thời gian quét nằm ở tương lai so với đồng hồ máy."),
    "SOURCE_PROBLEMS": ("WARNING", "Nguồn dữ liệu báo có vấn đề (xem chi tiết module)."),
    "DISCOVERY_NOT_AVAILABLE_FOR_THIS_RUN": ("WARNING", "Topology chạy khi KHÔNG có Discovery của lần chạy này (không dùng quét cũ)."),
    "LINKSPEED_NOT_AVAILABLE_FOR_THIS_RUN": ("WARNING", "Topology chạy khi KHÔNG có Link Speed của lần chạy này (không dùng ảnh chụp cũ)."),
    "SPEED_ASSIGNED_BUT_TOPOLOGY_NOT_ATTACHED": ("WARNING", "Có tốc độ nhưng Topology không xác nhận thiết bị gắn trực tiếp vào cổng đó."),
    "LINKSPEED_TOPOLOGY_PORT_MISMATCH": ("WARNING", "Cổng theo Link Speed khác cổng theo Topology."),
    "MAC_IN_MULTIPLE_SUBNETS": ("INFO", "Một MAC xuất hiện ở nhiều subnet; đã hợp nhất thành một thiết bị."),
    "LINK_SPEED_DIFFERS_BETWEEN_SUBNETS": ("WARNING", "Tốc độ của cùng một thiết bị khác nhau giữa các subnet (CONFLICT)."),
    "TOPOLOGY_DIFFERS_BETWEEN_SUBNETS": ("WARNING", "Vị trí topology của cùng một thiết bị khác nhau giữa các subnet (CONFLICT)."),
    "TOPOLOGY_STRUCTURE_DIFFERS_BETWEEN_SUBNET_RUNS": ("WARNING", "Cấu trúc topology khác nhau giữa các subnet; không tạo topology dùng chung."),
    "SUBNET_REJECTED": ("CRITICAL", "Subnet bị từ chối chạy (xem lý do)."),
    "SUBNET_SNAPSHOT_NOT_SAVED": ("CRITICAL", "Không lưu được snapshot của subnet."),
}
GAP_TEXT = {
    "NOT_READ": "Chưa đọc dữ liệu nguồn này.", "NOT_PROVIDED": "Nguồn không cung cấp dữ liệu.",
    "MAC_TABLE_NOT_READ": "Chưa đọc bảng MAC.", "LLDP_NOT_READ": "Chưa đọc LLDP.", "LLDP_UNKNOWN": "Chưa xác định được LLDP (không đọc được hoặc dữ liệu không đầy đủ): không kết luận kết nối trực tiếp.",
}


def status_counts(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    out = {k: 0 for k in IP_STATUSES}
    for r in rows:
        out[r["status"]] = out.get(r["status"], 0) + 1
    return out


def _freshness(steps: Optional[List[Dict[str, Any]]], name: str) -> Optional[str]:
    for s in steps or []:
        if s.get("step") == name or s.get("module") == name or s.get("name") == name:
            return s.get("freshness")
    return None


def dashboard(subnets: List[Dict[str, Any]], snaps: Dict[str, Dict[str, Any]], multi: Dict[str, Any], state: Dict[str, Any]) -> Dict[str, Any]:
    cards = []
    totals = {k: 0 for k in IP_STATUSES}
    for s in subnets:
        v = snaps.get(s["subnet_id"])
        if not v or not v.get("available"):
            cards.append({"subnet_id": s["subnet_id"], "cidr": s["cidr"], "name": s["name"], "available": False, "status": "NOT AVAILABLE"})
            continue
        sn = v["snapshot"]
        ipsum = sn["ip_summary"]["by_discovery_status"]
        for k in IP_STATUSES:
            totals[k] += ipsum.get(k, 0)
        cards.append({"subnet_id": s["subnet_id"], "cidr": s["cidr"], "name": s["name"], "available": True, "snapshot_id": sn["snapshot_id"],
                      "created_at": sn["created_at"], "overall_status": sn["overall_status"], "integrity": v["integrity"],
                      "ip_status": {k: ipsum.get(k, 0) for k in IP_STATUSES},
                      "modules": {k: sn["module_status"][k]["status"] for k in ("discovery", "linkspeed", "topology")},
                      "devices": sn["device_summary"], "links": sn["link_summary"]["topology"]["total"],
                      "link_speed_known": sn["link_summary"]["link_speed"]["with_speed"], "link_speed_total": sn["link_summary"]["link_speed"]["total"],
                      "loop_state": sn["loop_assessment"]["state"], "alerts": len(alerts_for(s, v)["alerts"])})
    return {"mode": state["mode"], "mode_label": state["modes"][state["mode"]]["label"], "subnets": cards, "totals": totals,
            "multi": None if not multi.get("available") else {"snapshot_id": multi["snapshot"]["snapshot_id"], "overall_status": multi["snapshot"]["overall_status"],
                                                               "created_at": multi["snapshot"]["created_at"], "summary": multi["snapshot"]["summary"],
                                                               "integrity": multi["integrity"]},
            "note": "Tổng số IP chỉ cộng các trạng thái Discovery đã lưu; không có số 'IP trống' vì không có đủ bằng chứng."}


def discovery_view(v: Dict[str, Any]) -> Dict[str, Any]:
    sn = v["snapshot"]
    dr = sn.get("discovery_result")
    if not dr:
        return {"available": False, "status": "NOT AVAILABLE", "message": "Bước Discovery của lần chạy này không có kết quả (%s)." % sn["module_status"]["discovery"].get("reason")}
    uni = {u["ip"]: u for u in sn["unified_devices"]}
    rows = []
    for r in dr["rows"]:
        u = uni.get(r["ip"])
        top = (u or {}).get("topology")
        flags = list(r.get("flags", []))
        conflict = ("MAC_SHARED_BY_MULTIPLE_IPS" in flags or "IP_CONFLICT_MULTI_MAC" in flags or (top or {}).get("status") == "CONFLICT" or
                    "CONFLICT" in flags)
        rows.append({"ip": r["ip"], "status": r["status"], "status_label": STATUS_LABEL.get(r["status"], r["status"]), "confidence": r["confidence"],
                     "reason": r["reason"], "reason_text": REASON_TEXT.get(r["reason"], r["reason"]), "macs": r["macs"], "hostnames": r["hostnames"],
                     "flags": flags, "conflict": bool(conflict), "icmp": r["icmp_state"], "arp": r["arp_state"], "probe_ok": r["probe_ok"],
                     "free_chain_scans": r.get("free_chain_scans"), "evidence": r.get("evidence", []),
                     "topology": None if not top else {"switch_id": top.get("switch_id"), "port": top.get("port"), "placement": top.get("placement"),
                                                       "status": top.get("status")}})
    return {"available": True, "source": {"scan_id": dr["scan_id"], "adapter": dr["adapter"], "observed_at": dr["finished_at"], "complete": dr["complete"],
                                          "arp_available": dr["arp_available"], "freshness_at_creation": sn["data_quality"]["inputs"].get("discovery", {}).get("freshness_at_creation"),
                                          "freshness_now": _freshness(v.get("steps"), "discovery")},
            "counts": status_counts(rows), "conflicts": sum(1 for r in rows if r["conflict"]), "rows": rows,
            "legend": STATUS_LABEL, "note": "POSSIBLY_FREE chỉ là 'có thể trống', không phải xác nhận IP trống. CONFLICT là cờ (badge) lấy từ dữ liệu có sẵn, không phải trạng thái IP của B2."}


def linkspeed_view(v: Dict[str, Any]) -> Dict[str, Any]:
    sn = v["snapshot"]
    lr = sn.get("linkspeed_result")
    if not lr:
        return {"available": False, "status": "NOT AVAILABLE", "message": "Bước Link Speed của lần chạy này không có kết quả (%s)." % sn["module_status"]["linkspeed"].get("reason")}
    rows = []
    for d in lr["devices"]:
        reason = d.get("unknown_reason")
        rows.append({"ip": d["ip"], "mac": d.get("mac"), "hostnames": d.get("hostnames", []), "speed_mbps": d.get("speed_mbps"), "group": d["group"],
                     "source": d.get("source"), "attribution": d.get("attribution_kind"), "switch": d.get("switch_name") or d.get("switch_id"),
                     "port": d.get("port_name"), "observed_at": d.get("observed_at"), "unknown_reason": reason,
                     "reason_text": LINKSPEED_REASON.get(reason, reason) if reason else None, "flags": d.get("flags", [])})
    return {"available": True, "source": {"snapshot_id": lr["snapshot_id"], "captured_at": lr["captured_at"], "collector": lr["collector"],
                                          "freshness_at_creation": sn["data_quality"]["inputs"].get("linkspeed", {}).get("freshness_at_creation"),
                                          "freshness_now": _freshness(v.get("steps"), "linkspeed")},
            "summary": lr["summary"], "switch_scope": lr["switch_scope"], "source_problems": lr["source_problems"], "rows": rows,
            "note": "Đây là tốc độ LIÊN KẾT của cổng switch, KHÔNG phải lưu lượng sử dụng (traffic). Không suy ra tốc độ từ IP/ping/ARP/MAC."}


def bandwidth_view(v: Dict[str, Any], doc: Any) -> Dict[str, Any]:
    """B8.1 Traffic Usage (bang thong). Chi Demo/Fixture: bo dem byte cua cong tu fixture + ket qua Link Speed de gan thiet bi."""
    from lnm.modules.bandwidth import service as BW
    sn = v["snapshot"]
    lr = sn.get("linkspeed_result")
    if doc is None:
        return {"available": False, "status": "NOT AVAILABLE", "message": "Chưa có nguồn bộ đếm lưu lượng (chỉ có dữ liệu mẫu cho dải 10.99.0.0/24). Đọc bộ đếm thật từ switch chưa được duyệt/triển khai."}
    if not lr:
        return {"available": False, "status": "NOT AVAILABLE", "message": "Chưa có kết quả Link Speed của lần chạy này nên chưa gán được thiết bị cho cổng (%s)." % sn["module_status"]["linkspeed"].get("reason")}
    ports = BW.build_port_rates(doc)
    devices = BW.build_device_rows(lr["devices"], ports)
    with_data = [d for d in devices if d["upload_bps"] is not None or d["download_bps"] is not None]
    flat = [p for s in ports["switches"] for p in s["ports"]]
    flat.sort(key=lambda p: -((p.get("in_bps") or 0) + (p.get("out_bps") or 0)))
    return {"available": True, "source": {"kind": "FIXTURE", "text": "Dữ liệu mẫu cố định, KHÔNG phải lưu lượng thật của mạng.", "note": doc.get("note")},
            "summary": {"devices": len(devices), "devices_with_data": len(with_data), "ports": len(flat),
                        "switches_not_read": [s["switch_id"] for s in ports["switches"] if s["status"] != "OK"]},
            "devices": devices, "ports": flat, "switches": [{k: s[k] for k in ("switch_id", "name", "status", "observed_at")} for s in ports["switches"]],
            "problems": ports["problems"],
            "note": "Đây là LƯU LƯỢNG THỰC TẾ qua cổng switch (bit/s, tính từ hai lần đọc bộ đếm byte), khác với Link Speed (tốc độ liên kết). "
                    "Upload = thiết bị gửi lên mạng; Download = mạng gửi xuống thiết bị. Chỉ gán số liệu cho thiết bị khi Link Speed đã gán được thiết bị cho cổng; "
                    "không gán được thì ghi rõ lý do, không đoán."}


def topology_view(v: Dict[str, Any]) -> Dict[str, Any]:
    sn = v["snapshot"]
    t = sn.get("topology_result")
    if not t:
        return {"available": False, "status": "NOT AVAILABLE", "message": "Bước Topology của lần chạy này không có kết quả (%s)." % sn["module_status"]["topology"].get("reason")}
    nodes = [{k: n.get(k) for k in ("node_id", "kind", "name", "managed", "ip", "macs", "data_status", "member_macs")} for n in t["nodes"]]
    dres = sn.get("discovery_result") or {}
    dstat = {r["ip"]: r["status"] for r in dres.get("rows", [])}          # B8.6: trang thai Discovery da luu theo IP (de ve den)
    for n in nodes:
        n["discovery_status"] = dstat.get(n.get("ip")) if n.get("ip") else None
    links = [{"link_id": l["link_id"], "kind": l["kind"], "a": l["a_device"], "a_port": l.get("a_port"), "b": l["b_device"], "b_port": l.get("b_port"),
              "status": l["status"], "confidence": l["confidence"], "warnings": l.get("warnings", []), "evidence_count": len(l.get("evidence", []))} for l in t["links"]]
    return {"available": True, "source": {"snapshot_id": t["snapshot_id"], "captured_at": t["captured_at"], "collector": t["collector"],
                                          "discovery_scan_id": t["discovery_scan_id"], "linkspeed_snapshot_id": t["linkspeed_snapshot_id"]},
            "activity_at": dres.get("finished_at"), "nodes": nodes, "links": links, "port_groups": t["port_groups"], "ports": [{k: p.get(k) for k in ("switch_id", "name", "role", "role_status", "role_confidence", "group_id", "mac_count")} for p in t["ports"]],
            "data_gaps": t["data_gaps"], "conflicts": t["conflicts"], "graph_notes": t["graph_notes"], "loop_assessment": t["loop_assessment"],
            "note": "Sơ đồ chỉ thể hiện liên kết có bằng chứng (kèm trạng thái/độ tin cậy). Loop KHÔNG được đánh giá ở B6: nhiều MAC/nhiều đường không phải bằng chứng loop."}


def alerts_for(subnet: Dict[str, Any], v: Dict[str, Any]) -> Dict[str, Any]:
    """Quy tac xep muc do (cua UI, chi PHAN LOAI du lieu co san - khong tao canh bao moi):
    CRITICAL = buoc FAILED / snapshot FAILED / loi toan ven / tu choi; WARNING = buoc PARTIAL, canh bao B4, mau thuan; INFO = khoang trong du lieu."""
    out: List[Dict[str, Any]] = []
    sid, cidr = subnet["subnet_id"], subnet["cidr"]

    def add(level, code, text, source, detail=None):
        out.append({"level": level, "code": code, "text": text, "source": source, "detail": detail, "subnet_id": sid, "cidr": cidr})
    if not v.get("available"):
        return {"alerts": []}
    sn = v["snapshot"]
    if v["integrity"] != "OK":
        add("CRITICAL", "INTEGRITY_ERROR", "Snapshot không qua kiểm tra toàn vẹn; KHÔNG tin cậy.", "integrated_snapshot", v["integrity"])
    if sn["overall_status"] == "FAILED":
        add("CRITICAL", "SNAPSHOT_FAILED", "Lần chạy tích hợp thất bại.", "integrated_snapshot")
    for k, m in sn["module_status"].items():
        if m["status"] == "FAILED":
            add("CRITICAL", "STEP_FAILED", "Bước %s thất bại." % k, k, m.get("reason"))
        elif m["status"] == "PARTIAL":
            add("WARNING", "STEP_PARTIAL", "Bước %s chỉ hoàn thành một phần." % k, k, m.get("reason"))
        elif m["status"] == "SKIPPED" and k != "configuration":
            add("INFO", "STEP_SKIPPED", "Bước %s bị bỏ qua." % k, k, m.get("reason"))
    for e in sn["errors"]:
        add("CRITICAL", "STEP_ERROR", "Lỗi ở bước %s (%s)." % (e.get("step"), e.get("type")), e.get("step"), e.get("message"))
    for w in sn["warnings"]:
        lvl, txt = ALERT_TEXT.get(w["code"], ("WARNING", "Cảnh báo từ B4 (xem chi tiết)."))
        add(lvl, w["code"], txt, w.get("step"), w.get("detail"))
    t = sn.get("topology_result") or {}
    for c in t.get("conflicts", []):
        add("WARNING", "TOPOLOGY_CONFLICT", "Topology có mâu thuẫn bằng chứng (giữ CONFLICT, không chọn bên nào).", "topology", str(c)[:300])
    for g in t.get("data_gaps", []):
        add("INFO", "DATA_GAP_%s" % g.get("reason"), "Khoảng trống dữ liệu: %s (%s)." % (g.get("switch_id"), g.get("source")), "topology",
            GAP_TEXT.get(g.get("reason"), g.get("detail")))
    for d in sn["unified_devices"]:
        for f in d.get("flags", []):
            if f in ("LINKSPEED_TOPOLOGY_PORT_MISMATCH", "SPEED_ASSIGNED_BUT_TOPOLOGY_NOT_ATTACHED"):
                add("WARNING", f, ALERT_TEXT[f][1], "integration", d["ip"])
    if sn["loop_assessment"]["state"] != "NOT_EVALUATED":
        add("CRITICAL", "LOOP_STATE_UNEXPECTED", "Trạng thái loop không phải NOT_EVALUATED.", "integrated_snapshot")
    return {"alerts": out}


def alerts_all(subnets, snaps, multi) -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    for s in subnets:
        items += alerts_for(s, snaps.get(s["subnet_id"], {}))["alerts"]
    if multi.get("available"):
        m = multi["snapshot"]
        if multi["integrity"] != "OK":
            items.append({"level": "CRITICAL", "code": "INTEGRITY_ERROR", "text": "Snapshot nhiều subnet không qua kiểm tra toàn vẹn.", "source": "multi", "detail": multi["integrity"], "subnet_id": None, "cidr": None})
        for e in m["errors"]:
            items.append({"level": "CRITICAL", "code": "MULTI_ERROR", "text": "Lỗi khi chạy nhiều subnet (%s)." % e.get("step"), "source": "multi", "detail": e.get("message"), "subnet_id": None, "cidr": None})
        seen = set()
        for w in m["warnings"]:
            if w["code"] in ("SUBNET_REJECTED", "SUBNET_SNAPSHOT_NOT_SAVED", "TOPOLOGY_STRUCTURE_DIFFERS_BETWEEN_SUBNET_RUNS") or w["code"] in (
                    "MAC_IN_MULTIPLE_SUBNETS", "LINK_SPEED_DIFFERS_BETWEEN_SUBNETS", "TOPOLOGY_DIFFERS_BETWEEN_SUBNETS"):
                lvl, txt = ALERT_TEXT.get(w["code"], ("WARNING", w["code"]))
                key = (w["code"], w.get("detail"))
                if key in seen:
                    continue
                seen.add(key)
                items.append({"level": lvl, "code": w["code"], "text": txt, "source": "multi", "detail": w.get("detail"), "subnet_id": None, "cidr": None})
    order = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    items.sort(key=lambda a: (order[a["level"]], a["code"], a.get("subnet_id") or ""))
    counts = {k: sum(1 for a in items if a["level"] == k) for k in order}
    return {"alerts": items, "counts": counts,
            "rule": "Mức độ do UI phân loại từ dữ liệu B4 có sẵn: CRITICAL = thất bại/toàn vẹn; WARNING = một phần/cảnh báo/mâu thuẫn; INFO = khoảng trống dữ liệu. UI không tạo cảnh báo mới bằng suy diễn."}
