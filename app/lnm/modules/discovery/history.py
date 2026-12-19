"""Doc lich su quet an toan (B2): kiem tra cau truc, trang thai tung ban ghi doi voi tung IP, cua so va chuoi xet trong.

Nguyen tac:
 - Bang chung CO MAT chi duoc dung khi ban ghi va ket qua cua IP do co cau truc hop le va gan dung IP.
   Ban ghi hong cau truc tuyet doi khong dong gop bang chung.
 - Bang chung VANG MAT chi duoc tinh khi quan sat hop le (quet day du, ARP kha dung, probe cua IP khong loi).
 - Moi ban ghi khong dung duoc de khang dinh vang mat (hong cau truc, quet do, khong ARP, loi probe, thieu IP)
   deu CAT chuoi, khong bi bo qua de cho du so lan.
"""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from lnm.modules.discovery.models import EVIDENCE_STRENGTH, IpStatus, normalize_mac, parse_aware
from lnm.modules.subnets.subnets import strict_ipv4

EVIDENCE = "EVIDENCE"
NO_EVIDENCE_VALID = "NO_EVIDENCE_VALID"
INVALID_STRUCT = "INVALID_STRUCT"   # hong cau truc: khong dong gop bang chung, cat chuoi
INVALID_OBS = "INVALID_OBS"         # cau truc tot nhung quan sat khong khang dinh duoc vang mat: cat chuoi

_STATUSES = {s.value for s in IpStatus}


@dataclass
class RecordView:
    ok: bool
    reason: str
    started: Optional[datetime] = None
    complete: bool = False
    arp_available: bool = False
    scan_id: Optional[str] = None
    by_ip: Dict[str, Dict[str, Any]] = field(default_factory=dict)


def _result_view(r: Any, net: ipaddress.IPv4Network) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Tra (ip, tom tat) neu ket qua hop le va gan dung IP trong dai host; nguoc lai None."""
    if not isinstance(r, dict):
        return None
    try:
        ip = strict_ipv4(r.get("ip"))
    except ValueError:
        return None
    if not (net.network_address < ip < net.broadcast_address):
        return None
    if r.get("status") not in _STATUSES or not isinstance(r.get("probe_ok"), bool):
        return None
    ev = r.get("evidence")
    if not isinstance(ev, list):
        return None
    for e in ev:
        if not (isinstance(e, dict) and e.get("kind") in EVIDENCE_STRENGTH and e.get("strength") == EVIDENCE_STRENGTH[e["kind"]]):
            return None
    status = r["status"]
    if status == IpStatus.ACTIVE.value and not ev:
        return None
    if status in (IpStatus.EXCLUDED.value, IpStatus.POSSIBLY_FREE.value) and ev:
        return None
    macs = r.get("macs", [])
    if not isinstance(macs, list) or any(normalize_mac(m) != m for m in macs):
        return None
    return str(ip), {"evidence": bool(ev), "probe_ok": r["probe_ok"], "macs": set(macs), "status": status}


def _view(rec: Any, cidr: str, net: ipaddress.IPv4Network, seen_ids: Set[str], prev_start: Optional[datetime]) -> RecordView:
    if not isinstance(rec, dict):
        return RecordView(False, "ban ghi khong phai doi tuong")
    sid = rec.get("scan_id")
    if not isinstance(sid, str) or not sid:
        return RecordView(False, "thieu scan_id")
    if sid in seen_ids:
        return RecordView(False, "scan_id trung", scan_id=sid)
    seen_ids.add(sid)
    if rec.get("cidr") != cidr:
        return RecordView(False, "cidr khong khop", scan_id=sid)
    try:
        started, finished = parse_aware(rec.get("started_at")), parse_aware(rec.get("finished_at"))
    except (ValueError, TypeError):
        return RecordView(False, "thoi gian khong hop le hoac khong co mui gio", scan_id=sid)
    if finished < started:
        return RecordView(False, "finished_at som hon started_at", scan_id=sid)
    if prev_start is not None and started <= prev_start:
        return RecordView(False, "thoi gian khong tang dan", scan_id=sid)
    if not isinstance(rec.get("complete"), bool) or not isinstance(rec.get("arp_available"), bool):
        return RecordView(False, "complete/arp_available khong hop le", scan_id=sid)
    results = rec.get("results")
    if not isinstance(results, list):
        return RecordView(False, "thieu results", scan_id=sid)
    by_ip: Dict[str, Dict[str, Any]] = {}
    dup: Set[str] = set()
    for r in results:
        v = _result_view(r, net)
        if v is None:
            continue
        ip, summ = v
        if ip in by_ip or ip in dup:
            dup.add(ip)
            by_ip.pop(ip, None)
        else:
            by_ip[ip] = summ
    return RecordView(True, "", started, rec["complete"], rec["arp_available"], sid, by_ip)


def annotate_history(records: Sequence[Any], cidr: str) -> List[RecordView]:
    """Phan tich lich su (cu -> moi). Moi ban ghi giu dung vi tri, du hong cau truc."""
    net = ipaddress.IPv4Network(cidr)
    views: List[RecordView] = []
    seen: Set[str] = set()
    prev: Optional[datetime] = None
    for rec in records:
        v = _view(rec, cidr, net, seen, prev)
        if v.ok:
            prev = v.started
        views.append(v)
    return views


def record_state(v: RecordView, ip: str) -> str:
    if not v.ok:
        return INVALID_STRUCT
    r = v.by_ip.get(ip)
    if r is None:
        return INVALID_STRUCT
    if r["evidence"]:
        return EVIDENCE
    if v.complete and v.arp_available and r["probe_ok"]:
        return NO_EVIDENCE_VALID
    return INVALID_OBS


def recent_evidence(views: Sequence[RecordView], ip: str, recent_window_scans: int) -> bool:
    """Co bang chung trong (recent_window_scans - 1) ban ghi lien truoc (cung lan hien tai la mot cua so)?"""
    n = recent_window_scans - 1
    if n <= 0:
        return False
    return any(record_state(v, ip) == EVIDENCE for v in list(views)[-n:])


def free_chain(views: Sequence[RecordView], ip: str, current_started: datetime) -> Tuple[int, Set[Any], timedelta]:
    """Chuoi lien tiep cac lan quet hop le KHONG bang chung, di lui tu lan hien tai (tinh ca lan hien tai).
    Dung ngay khi gap ban ghi co bang chung HOAC khong khang dinh duoc vang mat."""
    scans = 1
    dates = {current_started.date()}
    oldest = current_started
    for v in reversed(list(views)):
        if record_state(v, ip) != NO_EVIDENCE_VALID:
            break
        scans += 1
        dates.add(v.started.date())
        oldest = v.started
    return scans, dates, current_started - oldest


def last_known_macs(views: Sequence[RecordView], ip: str) -> Set[str]:
    for v in reversed(list(views)):
        if v.ok and ip in v.by_ip and v.by_ip[ip]["macs"]:
            return set(v.by_ip[ip]["macs"])
    return set()
