"""Gop quan sat va phan loai IP (B2). Ham thuan, khong I/O.

Thu tu quy tac (dung o quy tac dau tien khop):
  0. IP loai tru                                  -> EXCLUDED
  1. bang chung o lan quet nay                    -> ACTIVE (2 manh: HIGH, 1 manh: MEDIUM) hoac LIKELY_IN_USE (chi yeu: LOW)
  2. bang chung trong cac ban ghi hop le gan day  -> LIKELY_IN_USE (LOW, seen_recently)
  3. lan quet hien tai khong khang dinh duoc vang mat (quet do / khong ARP / loi probe cua IP) -> UNKNOWN
  4. chuoi lan quet hop le khong bang chung       -> POSSIBLY_FREE (LOW) neu du dieu kien, nguoc lai UNKNOWN
POSSIBLY_FREE yeu cau DONG THOI: >= min_free_scans lan quet hop le lien tiep, tren >= min_free_days ngay duong lich khac nhau,
VA khoang cach tu lan dau den lan cuoi cua chuoi >= min_free_days * 24 gio. Khong co trang thai "trong chac chan".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Dict, List, Optional, Sequence, Set

from lnm.modules.discovery import history as H
from lnm.modules.discovery.models import (ArpState, Confidence, DiscoveryParams, IcmpState, IpStatus, Observation,
                                          normalize_mac)


@dataclass
class Merged:
    icmp: str = IcmpState.NOT_ATTEMPTED.value
    macs_active: Set[str] = field(default_factory=set)
    macs_cache: Set[str] = field(default_factory=set)
    hostnames: Set[str] = field(default_factory=set)
    arp_error: bool = False
    arp_definitive: bool = False
    bad_mac: bool = False
    arp_unspecified: bool = False
    rtt_ms: Optional[float] = None


def _valid_hostname(h: str) -> bool:
    return 1 <= len(h) <= 253 and not any(ord(c) < 32 or ord(c) == 127 for c in h)


def merge(obs_list: Sequence[Observation]) -> Merged:
    """Gop moi quan sat cua mot IP, KHONG lam mat MAC nao."""
    m = Merged()
    reply = err = noreply = False
    for o in obs_list:
        if o.icmp is IcmpState.REPLY:
            reply = True
            if o.rtt_ms is not None and (m.rtt_ms is None or o.rtt_ms < m.rtt_ms):
                m.rtt_ms = float(o.rtt_ms)
        elif o.icmp is IcmpState.NO_REPLY:
            noreply = True
        elif o.icmp is IcmpState.ERROR:
            err = True
        if o.arp in (ArpState.ACTIVE_REPLY, ArpState.CACHE_ONLY):
            mac = normalize_mac(o.mac)
            if mac is None:
                m.bad_mac = True
                m.arp_error = True
            else:
                (m.macs_active if o.arp is ArpState.ACTIVE_REPLY else m.macs_cache).add(mac)
                m.arp_definitive = True
                if o.arp_unspecified:
                    m.arp_unspecified = True
        elif o.arp is ArpState.NO_ENTRY:
            m.arp_definitive = True
        else:
            m.arp_error = True
        if o.hostname is not None and isinstance(o.hostname, str):
            h = o.hostname.strip()
            if _valid_hostname(h):
                m.hostnames.add(h)
    if reply:
        m.icmp = IcmpState.REPLY.value
    elif err:
        m.icmp = IcmpState.ERROR.value
    elif noreply:
        m.icmp = IcmpState.NO_REPLY.value
    return m


def probe_ok(m: Merged, arp_available: bool) -> bool:
    """Quan sat cua RIENG IP nay hop le: ICMP xac dinh, va (neu ARP kha dung) ARP xac dinh, MAC dung dinh dang."""
    icmp_ok = m.icmp in (IcmpState.REPLY.value, IcmpState.NO_REPLY.value)
    arp_ok = (not arp_available) or (m.arp_definitive and not m.arp_error)
    return icmp_ok and arp_ok and not m.bad_mac


def _arp_summary(m: Merged, arp_available: bool) -> str:
    if m.macs_active:
        return ArpState.ACTIVE_REPLY.value
    if m.macs_cache:
        return ArpState.CACHE_ONLY.value
    if m.arp_error:
        return ArpState.ERROR.value
    if arp_available and m.arp_definitive:
        return ArpState.NO_ENTRY.value
    return ArpState.NOT_ATTEMPTED.value


def _result(ip: str, status: IpStatus, conf: Confidence, reasons: List[str], m: Merged, arp_available: bool,
            evidence: List[Dict[str, str]], flags: List[str], chain: Optional[Dict[str, Any]], ok: bool) -> Dict[str, Any]:
    macs = sorted(m.macs_active | m.macs_cache)
    return {
        "ip": ip, "status": status.value, "confidence": conf.value, "reason": reasons[0] if reasons else "",
        "reasons": reasons, "icmp_state": m.icmp, "arp_state": _arp_summary(m, arp_available), "probe_ok": ok,
        "evidence": evidence, "macs": macs, "macs_active": sorted(m.macs_active), "macs_cache": sorted(m.macs_cache),
        "mac": macs[0] if len(macs) == 1 else None, "hostnames": sorted(m.hostnames), "flags": sorted(flags),
        "free_chain": chain, "rtt_ms": m.rtt_ms,
    }


def excluded_result(ip: str) -> Dict[str, Any]:
    m = Merged()
    return _result(ip, IpStatus.EXCLUDED, Confidence.NONE, ["excluded"], m, False, [], [], None, False)


def classify_ip(ip: str, m: Merged, complete: bool, arp_available: bool, started: Any,
                views: Sequence[H.RecordView], params: DiscoveryParams) -> Dict[str, Any]:
    ok = probe_ok(m, arp_available)
    strong: List[str] = []
    weak: List[str] = []
    if m.icmp == IcmpState.REPLY.value:
        strong.append("icmp")
    if m.macs_active:
        strong.append("arp_active")
    if m.macs_cache:
        weak.append("arp_cache")
    if m.hostnames:
        weak.append("hostname")
    evidence = [{"kind": k, "strength": "strong"} for k in strong] + [{"kind": k, "strength": "weak"} for k in weak]

    flags: List[str] = []
    macs = m.macs_active | m.macs_cache
    if len(macs) >= 2:
        flags.append("IP_CONFLICT")
    prev = H.last_known_macs(views, ip)
    if macs and prev and not (macs & prev):
        flags.append("MAC_CHANGED")
    if m.bad_mac:
        flags.append("BAD_MAC")
    if m.arp_unspecified:
        flags.append("ARP_SOURCE_UNSPECIFIED")
    if evidence and not ok:
        flags.append("PROBE_PARTIAL")

    def out(status, conf, reasons, chain=None):
        return _result(ip, status, conf, reasons, m, arp_available, evidence, flags, chain, ok)

    # 1. bang chung o lan quet nay
    if strong:
        if len(strong) == 2:
            return out(IpStatus.ACTIVE, Confidence.HIGH, ["icmp+arp_active"])
        return out(IpStatus.ACTIVE, Confidence.MEDIUM, ["icmp_only" if strong[0] == "icmp" else "arp_active_only"])
    if weak:
        return out(IpStatus.LIKELY_IN_USE, Confidence.LOW, ["weak_evidence:" + ",".join(weak)])

    # 2. bang chung gan day (chi tu ban ghi co cau truc hop le, gan dung IP)
    if H.recent_evidence(views, ip, params.recent_window_scans):
        return out(IpStatus.LIKELY_IN_USE, Confidence.LOW, ["seen_recently"])

    # 3. lan quet hien tai khong khang dinh duoc vang mat
    reasons: List[str] = []
    if not complete:
        reasons.append("scan_incomplete")
    if not arp_available:
        reasons.append("arp_unavailable")
    if not ok:
        reasons.append("probe_error")
    if reasons:
        return out(IpStatus.UNKNOWN, Confidence.NONE, reasons)

    # 4. chuoi vang mat hop le
    scans, dates, span = H.free_chain(views, ip, started)
    chain = {"scans": scans, "days": len(dates), "span_hours": round(span.total_seconds() / 3600.0, 2)}
    if (scans >= params.min_free_scans and len(dates) >= params.min_free_days
            and span >= timedelta(days=params.min_free_days)):
        return out(IpStatus.POSSIBLY_FREE, Confidence.LOW, ["no_evidence_%d_scans_%d_days" % (scans, len(dates))], chain)
    return out(IpStatus.UNKNOWN, Confidence.NONE, ["insufficient_history"], chain)
