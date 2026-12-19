"""Dung do thi topology tu du lieu nguon (B3). Ham thuan, khong I/O. KHONG sua du lieu dau vao.

Nguyen tac:
 - Moi quan he luu: thiet bi/cong hai dau (neu xac dinh duoc), loai, bang chung (nguon, thoi diem), tin cay, trang thai, canh bao, mau thuan.
 - Thieu bang chung -> UNKNOWN / INSUFFICIENT_EVIDENCE. Khong tu dien thiet bi/cong con thieu; khong tao switch trung gian gia.
 - Mau thuan giua cac nguon -> trang thai CONFLICT, ha tin cay LOW, luu ca hai phia; khong tu chon mot ket qua.
 - Nhieu MAC / MAC o nhieu cong / topology thieu / du lieu mau thuan KHONG BAO GIO la bang chung vong lap (loop) trong B3.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from lnm.modules.topology.models import (Conf, InvDevice, LinkKind, NodeKind, Role, Status, SwitchData, TopologyInput)

Port = Tuple[str, int]


def _ts(d: datetime) -> str:
    return d.isoformat()


def _ev(kind: str, source: str, at: datetime, **extra: Any) -> Dict[str, Any]:
    e = {"kind": kind, "source": source, "observed_at": _ts(at)}
    e.update(extra)
    return e


class _Ctx:
    def __init__(self, inp: TopologyInput):
        self.inp = inp
        self.inv: Dict[str, InvDevice] = {d.device_id: d for d in inp.devices}
        self.infra_mac: Dict[str, str] = {m: d.device_id for d in inp.devices for m in d.macs}
        self.sw: Dict[str, SwitchData] = {s.switch_id: s for s in inp.switches}
        self.iface = {(s.switch_id, i.ifindex): i for s in inp.switches for i in s.ifaces}
        self.by_name = {(s.switch_id, i.name.lower()): i.ifindex for s in inp.switches for i in s.ifaces}
        self.group_of: Dict[Port, str] = {}
        self.groups = {g.group_id: g for g in inp.groups}
        for g in inp.groups:
            for m in g.members:
                self.group_of[(g.switch_id, m)] = g.group_id
        self.lag_members: Dict[Tuple[str, int], List[int]] = {}
        for s in inp.switches:
            for i in s.ifaces:
                if i.lag_id is not None:
                    self.lag_members.setdefault((s.switch_id, i.lag_id), []).append(i.ifindex)
        self.admin_role = {(r.switch_id, r.ifindex): r.role for r in inp.roles}
        self.segment_at = {(g.switch_id, g.ifindex): g for g in inp.segments}
        self.neigh: Dict[Port, list] = {}
        self.macs: Dict[Port, Dict[str, Set[Optional[int]]]] = {}
        for s in inp.switches:
            for n in s.neighbors:
                self.neigh.setdefault((s.switch_id, n.local_ifindex), []).append(n)
            for e in s.mac_entries:
                self.macs.setdefault((s.switch_id, e.ifindex), {}).setdefault(e.mac, set()).add(e.vlan)

    def lldp_ok(self, sid: str) -> bool:
        s = self.sw.get(sid)
        return bool(s and s.lldp_read_ok)

    def mac_ok(self, sid: str) -> bool:
        s = self.sw.get(sid)
        return bool(s and s.mac_read_ok)

    def is_lag(self, p: Port) -> bool:
        i = self.iface.get(p)
        return bool(i and i.lag_id is not None and len(self.lag_members.get((p[0], i.lag_id), [])) >= 2)

    def same_bundle(self, a: Port, b: Port) -> bool:
        if a == b:
            return True
        if a[0] != b[0]:
            return False
        if a in self.group_of and self.group_of.get(a) == self.group_of.get(b):
            return True
        ia, ib = self.iface.get(a), self.iface.get(b)
        return bool(ia and ib and ia.lag_id is not None and ia.lag_id == ib.lag_id and self.is_lag(a))

    def resolve(self, sid: str, port_id: str) -> Optional[int]:
        """Ten/so cong tren switch sid theo port_id cua LLDP. KHONG doan: khong khop chinh xac -> None."""
        if sid not in self.sw:
            return None
        k = (sid, port_id.lower())
        if k in self.by_name:
            return self.by_name[k]
        if port_id.isdigit() and (sid, int(port_id)) in self.iface:
            return int(port_id)
        return None

    def port_name(self, p: Optional[Port]) -> Optional[str]:
        i = self.iface.get(p) if p else None
        return i.name if i else None


def _confidence(evidence_kinds: Set[str], bidirectional: bool) -> Conf:
    if bidirectional and len(evidence_kinds) >= 2:
        return Conf.HIGH
    if len(evidence_kinds) >= 3:
        return Conf.HIGH
    if len(evidence_kinds) == 2:
        return Conf.MEDIUM
    return Conf.MEDIUM if evidence_kinds else Conf.NONE


def _lower(c: Conf) -> Conf:
    return {Conf.HIGH: Conf.MEDIUM, Conf.MEDIUM: Conf.LOW, Conf.LOW: Conf.LOW, Conf.NONE: Conf.NONE}[c]


def _link_id(kind: str, a: Any, b: Any) -> str:
    return "%s|%s|%s" % (kind, a, b)


def _build_lldp_links(cx: _Ctx, conflicts: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    claims = []   # (src_sid, ifindex, nb)
    for s in cx.inp.switches:
        for n in s.neighbors:
            claims.append((s.switch_id, n.local_ifindex, n))
    links: Dict[str, Dict[str, Any]] = {}
    for (A, ap, n) in claims:
        B = cx.infra_mac.get(n.chassis_mac)
        remote_id = B if B else "lldp:" + n.chassis_mac
        if B == A:
            conflicts.append({"type": "LLDP_SELF_NEIGHBOR", "switch_id": A, "ifindex": ap,
                              "detail": "hang xom LLDP la chinh switch nay; bo qua"})
            continue
        a_obs = cx.sw[A].observed_at
        warnings: List[str] = []
        conf_list: List[Dict[str, Any]] = []
        evidence = [_ev("lldp_neighbor", "lldp:%s" % A, a_obs, local_port=cx.port_name((A, ap)), remote_chassis=n.chassis_mac,
                        remote_port_id=n.port_id)]
        bp: Optional[int] = None
        bidir = False
        status = Status.LIKELY
        reverse_all = [(sid, ix, nb) for (sid, ix, nb) in claims if sid == B and cx.infra_mac.get(nb.chassis_mac) == A] if B else []
        if B in cx.sw:
            stated = cx.resolve(B, n.port_id)
            if stated is not None:
                bp = stated
                rev_here = [r for r in reverse_all if r[1] == bp]
            else:
                warnings.append("REMOTE_PORT_UNRESOLVED")
                rev_here = reverse_all if len(reverse_all) == 1 else []
                if len(reverse_all) > 1:
                    warnings.append("AMBIGUOUS_REVERSE_LLDP")
                if len(rev_here) == 1:
                    bp = rev_here[0][1]           # cong do CHINH switch B bao cao (khong phai suy doan)
                    warnings.remove("REMOTE_PORT_UNRESOLVED")
            if rev_here:
                r = rev_here[0]
                back = cx.resolve(A, r[2].port_id)
                evidence.append(_ev("lldp_neighbor", "lldp:%s" % B, cx.sw[B].observed_at, local_port=cx.port_name((B, r[1])),
                                    remote_chassis=r[2].chassis_mac, remote_port_id=r[2].port_id))
                if back is None:
                    warnings.append("REVERSE_PORT_TEXT_UNMATCHED")
                    bidir = True
                elif back == ap:
                    bidir = True
                else:
                    status = Status.CONFLICT
                    conf_list.append({"type": "LLDP_REVERSE_NAMES_OTHER_PORT",
                                      "detail": "LLDP phia %s noi cong %s nhung phia %s bao hang xom tai cong %s" % (
                                          A, cx.port_name((A, ap)), B, cx.port_name((A, back)))})
            elif reverse_all and bp is not None:
                status = Status.CONFLICT
                conf_list.append({"type": "LLDP_REVERSE_ON_DIFFERENT_PORT",
                                  "detail": "%s bao thay %s tai cong khac voi cong %s ma %s da neu" % (
                                      B, A, cx.port_name((B, bp)), A)})
            elif cx.lldp_ok(B):
                warnings.append("REVERSE_LLDP_MISSING")
            else:
                warnings.append("REMOTE_LLDP_NOT_AVAILABLE")
        else:
            warnings.append("REMOTE_DEVICE_HAS_NO_SWITCH_DATA")
        multi = len(cx.neigh.get((A, ap), [])) > 1
        if multi:
            warnings.append("MULTIPLE_LLDP_NEIGHBORS_ON_PORT")
        # MAC table nhat quan (MAC chassis cua doi tac thay tren dung cong) -> bang chung doc lap thu hai
        mac_cons = False
        if B and cx.mac_ok(A):
            tmac = set(cx.inv[B].macs)
            on_port = set(cx.macs.get((A, ap), {})) & tmac
            elsewhere = [p for p, mm in cx.macs.items() if p[0] == A and not cx.same_bundle(p, (A, ap)) and set(mm) & tmac]
            if on_port and not elsewhere:
                mac_cons = True
                evidence.append(_ev("mac_forwarding_consistent", "mac_table:%s" % A, a_obs, port=cx.port_name((A, ap)),
                                    macs=sorted(on_port)))
            if elsewhere:
                status = Status.CONFLICT
                conf_list.append({"type": "MAC_TABLE_CONTRADICTS_LLDP", "detail": "MAC chassis cua %s thay tren cong %s cua %s, khong phai cong LLDP %s" % (
                    B, cx.port_name(elsewhere[0]), A, cx.port_name((A, ap)))})
        if B in cx.sw and bp is not None and cx.mac_ok(B):
            tmac = set(cx.inv[A].macs)
            on_port = set(cx.macs.get((B, bp), {})) & tmac
            elsewhere = [p for p, mm in cx.macs.items() if p[0] == B and not cx.same_bundle(p, (B, bp)) and set(mm) & tmac]
            if on_port and not elsewhere:
                mac_cons = True
                evidence.append(_ev("mac_forwarding_consistent", "mac_table:%s" % B, cx.sw[B].observed_at,
                                    port=cx.port_name((B, bp)), macs=sorted(on_port)))
            if elsewhere:
                status = Status.CONFLICT
                conf_list.append({"type": "MAC_TABLE_CONTRADICTS_LLDP", "detail": "MAC chassis cua %s thay tren cong %s cua %s, khong phai cong LLDP %s" % (
                    A, cx.port_name(elsewhere[0]), B, cx.port_name((B, bp)))})
        kinds = {"lldp_a"} | ({"lldp_b"} if bidir else set()) | ({"mac"} if mac_cons else set())
        if status != Status.CONFLICT:
            if len(kinds) >= 2 and not multi:
                status = Status.CONFIRMED
            conf = _confidence(kinds, bidir)
            if "REVERSE_LLDP_MISSING" in warnings or multi or "AMBIGUOUS_REVERSE_LLDP" in warnings:
                conf = Conf.LOW if status == Status.LIKELY else _lower(conf)
        else:
            conf = Conf.LOW
        if B is None:
            kind, remote_kind = LinkKind.SWITCH_TO_INTERMEDIATE, NodeKind.DISCOVERED_DEVICE
        elif cx.inv[B].kind == "router":
            kind, remote_kind = LinkKind.SWITCH_TO_ROUTER, NodeKind.ROUTER
        elif cx.inv[B].kind == "switch":
            kind, remote_kind = LinkKind.SWITCH_TO_SWITCH, NodeKind.SWITCH
        else:
            kind, remote_kind = LinkKind.SWITCH_TO_INTERMEDIATE, NodeKind.INFRA_OTHER
        a_end, b_end = (A, ap), (remote_id, bp)
        if bp is not None and (remote_id, bp) < (A, ap):
            a_end, b_end = b_end, a_end
        key = _link_id(kind.value, "%s:%s" % (a_end[0], a_end[1] if a_end[1] is not None else "-"),
                       "%s:%s" % (b_end[0], b_end[1] if b_end[1] is not None else "-"))
        if key in links:
            L = links[key]
            for e in evidence:
                if e not in L["evidence"]:
                    L["evidence"].append(e)
            L["_kinds"] |= kinds
            L["warnings"] = sorted(set(L["warnings"]) | set(warnings))
            L["conflicts"] += [c for c in conf_list if c not in L["conflicts"]]
            if conf_list:
                L["status"], L["confidence"] = Status.CONFLICT.value, Conf.LOW.value
            elif L["status"] != Status.CONFLICT.value:
                # hai chieu duoc gop: xet lai
                bd = "lldp_b" in L["_kinds"]
                L["_kinds"] |= kinds
                L["status"] = (Status.CONFIRMED if len(L["_kinds"]) >= 2 and "MULTIPLE_LLDP_NEIGHBORS_ON_PORT" not in L["warnings"]
                               else Status.LIKELY).value
                cm = _confidence(L["_kinds"], bd or "lldp_b" in L["_kinds"])
                if {"REVERSE_LLDP_MISSING", "MULTIPLE_LLDP_NEIGHBORS_ON_PORT", "AMBIGUOUS_REVERSE_LLDP"} & set(L["warnings"]):
                    cm = Conf.LOW if L["status"] == Status.LIKELY.value else _lower(cm)
                L["confidence"] = cm.value
            continue
        links[key] = {"link_id": key, "kind": kind.value, "a_device": a_end[0], "a_port": a_end[1], "b_device": b_end[0],
                      "b_port": b_end[1], "b_kind": remote_kind.value, "b_name": n.sys_name if B is None else cx.inv[B].name,
                      "b_chassis": n.chassis_mac, "evidence": evidence, "status": status.value, "confidence": conf.value,
                      "warnings": sorted(set(warnings)), "conflicts": conf_list, "_kinds": kinds, "members": [], "behind_macs": [],
                      "link_speed": None}
    for L in links.values():
        L.pop("_kinds", None)
    return links


# ---------------------------------------------------------------------------------------------- vai tro cong
def _classify_ports(cx: _Ctx, links: Dict[str, Dict[str, Any]]) -> Dict[Port, Dict[str, Any]]:
    link_at: Dict[Port, List[Dict[str, Any]]] = {}
    for L in links.values():
        link_at.setdefault((L["a_device"], L["a_port"]), []).append(L)
        if L["b_port"] is not None:
            link_at.setdefault((L["b_device"], L["b_port"]), []).append(L)
    out: Dict[Port, Dict[str, Any]] = {}
    for s in cx.inp.switches:
        sid = s.switch_id
        for i in s.ifaces:
            p = (sid, i.ifindex)
            mm = cx.macs.get(p, {})
            infra = {m for m in mm if m in cx.infra_mac}
            other = {m for m in mm if m not in cx.infra_mac}
            claims: Dict[str, List[Dict[str, Any]]] = {}
            flags: List[str] = []
            conflicts: List[Dict[str, Any]] = []
            lldp_ok, mac_ok = cx.lldp_ok(sid), cx.mac_ok(sid)
            if not lldp_ok:
                flags.append("LLDP_NOT_READ" if s.lldp_read_ok is False else "LLDP_NOT_PROVIDED")
            if not mac_ok:
                flags.append("MAC_TABLE_NOT_READ" if s.mac_read_ok is False else "MAC_TABLE_NOT_PROVIDED")
            ar = cx.admin_role.get(p)
            if ar:
                claims.setdefault(ar.upper(), []).append({"kind": "admin_declared_role", "source": "admin", "observed_at": None,
                                                         "strength": "admin"})
            if cx.is_lag(p):
                claims.setdefault("LAG", []).append({"kind": "switch_reported_lag", "source": "switch:%s" % sid,
                                                    "observed_at": s.observed_at.isoformat(), "strength": "device", "lag_id": i.lag_id})
            elif i.lag_id is not None:
                flags.append("LAG_ID_ON_SINGLE_PORT_UNCONFIRMED")
            for L in link_at.get(p, []):
                if L["status"] == Status.CONFLICT.value:
                    conflicts.append({"type": "LINK_CONFLICT", "detail": "lien ket %s mau thuan" % L["link_id"]})
                elif L["status"] == Status.INSUFFICIENT_EVIDENCE.value:
                    flags.append("INFRA_MAC_SEEN_WITHOUT_LLDP")
                else:
                    claims.setdefault("UPLINK", []).append({"kind": "link_evidence", "source": L["link_id"], "observed_at": None,
                                                           "strength": L["status"]})
            vlans = {v for e in mm.values() for v in e if v is not None}
            if i.vlan_mode == "trunk":
                claims.setdefault("TRUNK", []).append({"kind": "switch_reported_vlan_mode_trunk", "source": "switch:%s" % sid,
                                                      "observed_at": s.observed_at.isoformat(), "strength": "device"})
                if len(vlans) >= 2:
                    claims["TRUNK"].append({"kind": "multiple_vlans_in_mac_table", "source": "mac_table:%s" % sid,
                                            "observed_at": s.observed_at.isoformat(), "strength": "device"})
            access_ev = []
            if i.vlan_mode == "access":
                access_ev.append({"kind": "switch_reported_vlan_mode_access", "source": "switch:%s" % sid,
                                  "observed_at": s.observed_at.isoformat(), "strength": "device"})
            has_nb = bool(cx.neigh.get(p))
            if lldp_ok and mac_ok and not has_nb and len(other) == 1 and not infra and not cx.is_lag(p) and p not in cx.group_of:
                access_ev.append({"kind": "single_mac_and_no_lldp_neighbor", "source": "mac_table+lldp:%s" % sid,
                                  "observed_at": s.observed_at.isoformat(), "strength": "device"})
            if len(access_ev) >= 2 or (access_ev and ar == "access"):
                claims.setdefault("ACCESS", []).extend(access_ev)
            elif access_ev:
                flags.append("ACCESS_SINGLE_INDICATOR_NOT_ENOUGH")
            if len(other) >= 2:
                flags.append("MULTI_MAC")
            if p in cx.group_of:
                flags.append("ADMIN_PORT_GROUP")
            # ----------------------------------------------------------------------- phan xu
            role, status, conf, evidence = Role.UNKNOWN, Status.UNKNOWN, Conf.NONE, []
            if conflicts:
                status, conf = Status.CONFLICT, Conf.LOW
            elif ar:
                if ar == "access":
                    contra = [r for r in ("UPLINK", "LAG", "TRUNK") if r in claims] or (["MULTI_MAC"] if len(other) >= 2 else [])
                else:
                    contra = ["ACCESS"] if "ACCESS" in claims else []
                if contra:
                    conflicts.append({"type": "ADMIN_ROLE_CONTRADICTED", "detail": "quan tri vien khai bao %s nhung bang chung cho thay %s" % (ar.upper(), ",".join(contra))})
                    status, conf = Status.CONFLICT, Conf.LOW
                else:
                    role, status, conf = Role(ar.upper()), Status.CONFIRMED, Conf.HIGH
                    evidence = claims[ar.upper()]
            elif "LAG" in claims:
                role, status, conf, evidence = Role.LAG, Status.CONFIRMED, Conf.HIGH, claims["LAG"]
            elif "UPLINK" in claims:
                confirmed = any(c["strength"] == Status.CONFIRMED.value for c in claims["UPLINK"])
                role = Role.UPLINK
                status, conf = (Status.CONFIRMED, Conf.HIGH) if confirmed else (Status.LIKELY, Conf.MEDIUM)
                evidence = claims["UPLINK"]
            elif "TRUNK" in claims:
                role = Role.TRUNK
                if len(claims["TRUNK"]) >= 2:
                    status, conf = Status.CONFIRMED, Conf.HIGH
                else:
                    status, conf = Status.LIKELY, Conf.MEDIUM
                evidence = claims["TRUNK"]
            elif "ACCESS" in claims:
                role, status, conf, evidence = Role.ACCESS, Status.LIKELY, Conf.MEDIUM, claims["ACCESS"]
            else:
                if not lldp_ok or not mac_ok or other or infra:
                    status = Status.INSUFFICIENT_EVIDENCE
                if len(other) >= 2 and "MULTI_MAC" not in flags:
                    flags.append("MULTI_MAC")
            if role == Role.ACCESS and len(other) >= 2:
                role, status, conf = Role.UNKNOWN, Status.CONFLICT, Conf.LOW
            out[p] = {"switch_id": sid, "ifindex": i.ifindex, "name": i.name, "label": i.label, "oper_status": i.oper_status,
                      "vlan_mode": i.vlan_mode, "lag_id": i.lag_id, "group_id": cx.group_of.get(p),
                      "role": role.value, "role_status": status.value, "role_confidence": conf.value,
                      "role_evidence": evidence, "conflicts": conflicts, "flags": sorted(set(flags)),
                      "mac_count": len(mm) if mac_ok else None, "macs": sorted(mm) if mac_ok else [],
                      "lldp_neighbor_count": len(cx.neigh.get(p, [])) if lldp_ok else None,
                      "observed_at": s.observed_at.isoformat()}
    return out


# ---------------------------------------------------------------------------------------------- lien ket chi co MAC chassis
def _build_mac_only_links(cx: _Ctx, links: Dict[str, Dict[str, Any]], gaps: List[Dict[str, Any]]) -> None:
    """MAC chassis cua thiet bi ha tang thay tren mot cong nhung KHONG co bang chung LLDP: chi la bang chung don le
    -> INSUFFICIENT_EVIDENCE (khong khang dinh noi truc tiep: thiet bi co the cach vai chang)."""
    covered: Set[Tuple[Port, str]] = set()
    link_ports: Set[Port] = set()
    for L in links.values():
        covered.add(((L["a_device"], L["a_port"]), L["b_device"]))
        link_ports.add((L["a_device"], L["a_port"]))
        if L["b_port"] is not None:
            covered.add(((L["b_device"], L["b_port"]), L["a_device"]))
            link_ports.add((L["b_device"], L["b_port"]))
    for s in cx.inp.switches:
        if not cx.mac_ok(s.switch_id):
            continue
        sightings: Dict[str, List[int]] = {}
        for (sid, ix), mm in cx.macs.items():
            if sid != s.switch_id:
                continue
            for m in mm:
                dev = cx.infra_mac.get(m)
                # MAC chassis thay tren cong da co lien ket khac: nam "phia sau" lien ket do, khong tao lien ket moi
                if dev and dev != s.switch_id and (s.switch_id, ix) not in link_ports:
                    sightings.setdefault(dev, []).append(ix)
        for dev, ports in sorted(sightings.items()):
            ports = sorted(set(ports))
            if any(((s.switch_id, ix), dev) in covered for ix in ports):
                continue
            if len(ports) > 1 and not all(cx.same_bundle((s.switch_id, ports[0]), (s.switch_id, q)) for q in ports[1:]):
                gaps.append({"switch_id": s.switch_id, "source": "MAC_TABLE", "reason": "INFRA_MAC_ON_MULTIPLE_PORTS",
                             "detail": "MAC chassis cua %s thay tren nhieu cong %s; khong tao lien ket" % (
                                 dev, [cx.port_name((s.switch_id, q)) for q in ports])})
                continue
            ix = ports[0]
            kind = {"switch": LinkKind.SWITCH_TO_SWITCH, "router": LinkKind.SWITCH_TO_ROUTER}.get(cx.inv[dev].kind, LinkKind.SWITCH_TO_INTERMEDIATE)
            rk = {"switch": NodeKind.SWITCH, "router": NodeKind.ROUTER}.get(cx.inv[dev].kind, NodeKind.INFRA_OTHER)
            key = _link_id(kind.value, "%s:%d" % (s.switch_id, ix), "%s:-" % dev)
            links[key] = {"link_id": key, "kind": kind.value, "a_device": s.switch_id, "a_port": ix, "b_device": dev, "b_port": None,
                          "b_kind": rk.value, "b_name": cx.inv[dev].name, "b_chassis": cx.inv[dev].macs[0],
                          "evidence": [_ev("mac_forwarding_only", "mac_table:%s" % s.switch_id, s.observed_at,
                                           port=cx.port_name((s.switch_id, ix)))],
                          "status": Status.INSUFFICIENT_EVIDENCE.value, "confidence": Conf.LOW.value,
                          "warnings": ["NO_LLDP_EVIDENCE", "DIRECT_ATTACHMENT_NOT_VERIFIED"], "conflicts": [], "members": [],
                          "behind_macs": [], "link_speed": None}


# ---------------------------------------------------------------------------------------------- do thi day du
def build_topology(inp: TopologyInput, discovery_rows: Sequence[Dict[str, Any]] = (),
                   linkspeed_rows: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
    cx = _Ctx(inp)
    gaps: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []
    for s in inp.switches:
        for src, ok in (("LLDP", s.lldp_read_ok), ("MAC_TABLE", s.mac_read_ok)):
            if ok is not True:
                gaps.append({"switch_id": s.switch_id, "source": src, "reason": "NOT_READ" if ok is False else "NOT_PROVIDED",
                             "detail": "khong co du lieu %s: khong ket luan tu nguon nay" % src})
    for d in inp.devices:
        if d.kind in ("switch", "router") and d.device_id not in cx.sw:
            gaps.append({"switch_id": d.device_id, "source": "SWITCH_DATA", "reason": "NOT_PROVIDED",
                         "detail": "thiet bi trong danh muc nhung khong co du lieu cong/bang MAC hop le"})
    for sid in inp.dropped_switch_ids:
        gaps.append({"switch_id": sid, "source": "SWITCH_DATA", "reason": "INVALID_SOURCE_DROPPED",
                     "detail": "du lieu switch hong cau truc bi loai (xem source_problems)"})

    links = _build_lldp_links(cx, conflicts)
    _build_mac_only_links(cx, links, gaps)
    # phan doan khong quan ly bi LLDP phu dinh
    for L in links.values():
        for end in (("a_device", "a_port"), ("b_device", "b_port")):
            pk = (L[end[0]], L[end[1]])
            if pk in cx.segment_at and L["status"] in (Status.CONFIRMED.value, Status.LIKELY.value):
                c = {"type": "ADMIN_SEGMENT_CONTRADICTED_BY_LLDP", "detail": "cong %s khai bao phan doan khong quan ly nhung co lien ket %s" % (
                    cx.port_name(pk), L["link_id"])}
                L["conflicts"].append(c)
                L["status"], L["confidence"] = Status.CONFLICT.value, Conf.LOW.value
    ports = _classify_ports(cx, links)

    link_ports: Set[Port] = set()
    for L in links.values():
        link_ports.add((L["a_device"], L["a_port"]))
        if L["b_port"] is not None:
            link_ports.add((L["b_device"], L["b_port"]))
    lldp_chassis = {n.chassis_mac for s in inp.switches for n in s.neighbors}

    # don vi gan ket: cong don hoac nhom cong
    units: Dict[Tuple, Dict[str, Any]] = {}
    behind: Dict[str, List[Port]] = {}
    for s in inp.switches:
        if not cx.mac_ok(s.switch_id):
            continue
        for i in s.ifaces:
            p = (s.switch_id, i.ifindex)
            mm = {m: v for m, v in cx.macs.get(p, {}).items() if m not in cx.infra_mac and m not in lldp_chassis}
            if not mm:
                continue
            gid = cx.group_of.get(p)
            members = cx.groups[gid].members if gid else (i.ifindex,)
            is_link = any((s.switch_id, m) in link_ports for m in members)
            if is_link:
                for m in mm:
                    behind.setdefault(m, []).append(p)
                continue
            key = ("G", gid) if gid else ("P", s.switch_id, i.ifindex)
            u = units.setdefault(key, {"switch_id": s.switch_id, "members": list(members), "gid": gid, "macs": {}, "present_on": {}})
            for m in mm:
                u["macs"].setdefault(m, set()).update(mm[m])
                u["present_on"].setdefault(m, set()).add(i.ifindex)

    mac_units: Dict[str, List[Tuple]] = {}
    for k, u in units.items():
        for m in u["macs"]:
            mac_units.setdefault(m, []).append(k)
    for m, ks in sorted(mac_units.items()):
        if len(ks) > 1:
            conflicts.append({"type": "MAC_ON_MULTIPLE_EDGE_UNITS", "mac": m,
                              "units": [str(k[1:] if k[0] == "P" else k[1]) for k in ks],
                              "detail": "MAC xuat hien o nhieu cong dau cuoi/nhom cong khac nhau; KHONG phai bang chung loop"})

    nodes: Dict[str, Dict[str, Any]] = {}
    for d in inp.devices:
        kind = {"switch": NodeKind.SWITCH, "router": NodeKind.ROUTER}.get(d.kind, NodeKind.INFRA_OTHER)
        nodes[d.device_id] = {"node_id": d.device_id, "kind": kind.value, "name": d.name, "managed": d.device_id in cx.sw,
                              "macs": list(d.macs), "origin": "inventory", "ip": None, "hostnames": [],
                              "data_status": "HAS_SWITCH_DATA" if d.device_id in cx.sw else "NO_SWITCH_DATA"}
    for L in links.values():
        if L["b_device"] not in nodes:
            nodes[L["b_device"]] = {"node_id": L["b_device"], "kind": L["b_kind"], "name": L["b_name"], "managed": False,
                                    "macs": [L["b_chassis"]], "origin": "lldp", "ip": None, "hostnames": [], "data_status": "NO_SWITCH_DATA"}
    for g in inp.segments:
        nodes[g.segment_id] = {"node_id": g.segment_id, "kind": NodeKind.UNMANAGED_SWITCH.value, "name": g.name, "managed": False,
                               "macs": [], "origin": "admin_declared", "ip": None, "hostnames": [], "data_status": "NO_SWITCH_DATA"}

    disc: Dict[str, List[Dict[str, Any]]] = {}
    for r in discovery_rows:
        if r.get("status") in ("ACTIVE", "LIKELY_IN_USE"):
            for m in r.get("macs", []):
                disc.setdefault(m, []).append(r)
    for n in nodes.values():
        if n["origin"] == "inventory":
            rows = [r for m in n["macs"] for r in disc.get(m, [])]
            if rows:
                n["ip"] = rows[0]["ip"]
    ls: Dict[str, Dict[str, Any]] = {r["mac"]: r for r in linkspeed_rows if r.get("mac")}

    def ep_node(mac: str) -> str:
        nid = "ep:" + mac
        if nid not in nodes:
            rows = disc.get(mac, [])
            ips = sorted({r["ip"] for r in rows}, key=lambda x: tuple(int(q) for q in x.split(".")))
            fl = ["MAC_SHARED_BY_MULTIPLE_IPS"] if len(ips) > 1 else []
            nodes[nid] = {"node_id": nid, "kind": NodeKind.ENDPOINT.value, "name": (rows[0].get("hostnames") or [mac])[0] if rows else mac,
                          "managed": False, "macs": [mac], "origin": "mac_table", "ip": ips[0] if len(ips) == 1 else None,
                          "ips": ips, "hostnames": sorted({h for r in rows for h in r.get("hostnames", [])}),
                          "discovery_status": rows[0]["status"] if rows else None, "flags": fl, "data_status": "SEEN_IN_MAC_TABLE"}
        return nid

    endpoints: Dict[str, Dict[str, Any]] = {}

    def rec(mac: str, placement: str, **kw: Any) -> None:
        e = endpoints.setdefault(mac, {"mac": mac, "node_id": ep_node(mac), "placements": [], "sightings": [], "link_id": None,
                                       "status": Status.UNKNOWN.value, "confidence": Conf.NONE.value, "notes": []})
        e["placements"].append(placement)
        for k, v in kw.items():
            if k == "sighting":
                e["sightings"].append(v)
            elif k == "note":
                e["notes"].append(v)
            else:
                e[k] = v

    def sw_obs(sid: str) -> datetime:
        return cx.sw[sid].observed_at

    for key, u in sorted(units.items(), key=lambda kv: str(kv[0])):
        sid, gid = u["switch_id"], u["gid"]
        mem = u["members"]
        macs = sorted(u["macs"])
        a_port = None if gid else mem[0]
        pname = cx.groups[gid].label or gid if gid else cx.port_name((sid, mem[0]))
        base_ev = _ev("mac_forwarding_table", "mac_table:%s" % sid, sw_obs(sid), port=pname, macs=macs)
        info: List[str] = []
        warn: List[str] = []
        seg = cx.segment_at.get((sid, mem[0])) if not gid else None
        sightings = [{"switch_id": sid, "ifindex": m, "port": cx.port_name((sid, m)), "group_id": gid} for m in mem
                     if any(m in u["present_on"][x] for x in macs)]
        multi_elsewhere = [m for m in macs if len(mac_units[m]) > 1]
        if gid and any(len(u["present_on"][m]) > 1 for m in macs):
            info.append("EXPECTED_MAC_PRESENCE_ON_MULTIPLE_GROUP_MEMBERS")
        if not (cx.lldp_ok(sid)):
            warn.append("NO_LLDP_DATA")
        if seg:
            kind, bnode = LinkKind.SWITCH_TO_INTERMEDIATE, seg.segment_id
            if len(macs) >= 2:
                st, cf = Status.CONFIRMED, Conf.HIGH
            else:
                st, cf = Status.LIKELY, Conf.MEDIUM
            lk = {"link_id": _link_id(kind.value, "%s:%d" % (sid, mem[0]), "%s:-" % bnode), "kind": kind.value, "a_device": sid,
                  "a_port": mem[0], "b_device": bnode, "b_port": None, "b_kind": NodeKind.UNMANAGED_SWITCH.value,
                  "b_name": seg.name, "b_chassis": None,
                  "evidence": [_ev("admin_declared_segment", "admin", sw_obs(sid)), base_ev], "status": st.value,
                  "confidence": cf.value, "warnings": warn, "conflicts": [], "members": macs, "behind_macs": macs, "link_speed": None}
            lk["a_group"] = None
            lk["info"] = info
            links[lk["link_id"]] = lk
            for m in macs:
                nid = ep_node(m)
                el = {"link_id": _link_id(LinkKind.INTERMEDIATE_TO_ENDPOINT.value, bnode, nid), "kind": LinkKind.INTERMEDIATE_TO_ENDPOINT.value,
                      "a_device": bnode, "a_port": None, "b_device": nid, "b_port": None, "b_kind": NodeKind.ENDPOINT.value,
                      "b_name": nodes[nid]["name"], "b_chassis": m, "evidence": [base_ev], "status": Status.LIKELY.value,
                      "confidence": Conf.MEDIUM.value, "warnings": ["PORT_ON_UNMANAGED_SWITCH_UNKNOWN"], "conflicts": [],
                      "members": [], "behind_macs": [], "link_speed": None, "a_group": None, "info": []}
                if m in multi_elsewhere:
                    el["status"], el["confidence"] = Status.CONFLICT.value, Conf.LOW.value
                    el["conflicts"].append({"type": "MAC_ON_MULTIPLE_EDGE_UNITS", "detail": "MAC con xuat hien o noi khac"})
                links[el["link_id"]] = el
                rec(m, "BEHIND_UNMANAGED_SEGMENT", link_id=el["link_id"], status=el["status"], confidence=el["confidence"],
                    sighting=sightings[0] if sightings else None)
            continue
        if len(macs) >= 2:
            bid = "branch:%s:%s" % (sid, gid if gid else mem[0])
            nodes[bid] = {"node_id": bid, "kind": NodeKind.UNKNOWN_BRANCH.value, "name": "Nhanh chua xac dinh sau %s" % pname,
                          "managed": False, "macs": [], "origin": "derived_unknown", "ip": None, "hostnames": [],
                          "member_macs": macs, "data_status": "UNKNOWN"}
            kind = LinkKind.SWITCH_TO_UNKNOWN_BRANCH
            lk = {"link_id": _link_id(kind.value, "%s:%s" % (sid, gid if gid else mem[0]), bid), "kind": kind.value, "a_device": sid,
                  "a_port": a_port, "b_device": bid, "b_port": None, "b_kind": NodeKind.UNKNOWN_BRANCH.value,
                  "b_name": nodes[bid]["name"], "b_chassis": None, "evidence": [base_ev],
                  "status": Status.INSUFFICIENT_EVIDENCE.value, "confidence": Conf.LOW.value,
                  "warnings": warn + ["INTERMEDIATE_DEVICE_UNIDENTIFIED", "MULTI_MAC_BEHIND_PORT"], "conflicts": [],
                  "members": macs, "behind_macs": macs, "link_speed": None, "a_group": gid, "info": info}
            if gid:
                lk["group_ports"] = [cx.port_name((sid, m)) for m in mem]
            for m in multi_elsewhere:
                lk["warnings"].append("MEMBER_MAC_SEEN_ELSEWHERE:" + m)
            links[lk["link_id"]] = lk
            for m in macs:
                rec(m, "BEHIND_UNKNOWN_BRANCH", link_id=lk["link_id"], status=lk["status"], confidence=lk["confidence"],
                    sighting=sightings[0] if sightings else None)
            continue
        # mot MAC duy nhat
        m = macs[0]
        nid = ep_node(m)
        kind = LinkKind.SWITCH_TO_ENDPOINT
        role = ports.get((sid, mem[0]), {}) if not gid else None
        if gid:
            st, cf = Status.LIKELY, Conf.MEDIUM
            info.append("ADMIN_PORT_GROUP")
            if all(cx.is_lag((sid, q)) for q in mem) and len({cx.iface[(sid, q)].lag_id for q in mem}) == 1:
                info.append("LAG_CONFIRMED_BY_SWITCH")
        elif role.get("role") == "ACCESS" and role.get("role_status") == Status.CONFIRMED.value:
            st, cf = Status.CONFIRMED, Conf.HIGH
        elif role.get("role") == "ACCESS":
            st, cf = Status.LIKELY, Conf.MEDIUM
        else:
            st, cf = Status.LIKELY, Conf.LOW
        lk = {"link_id": _link_id(kind.value, "%s:%s" % (sid, gid if gid else mem[0]), nid), "kind": kind.value, "a_device": sid,
              "a_port": a_port, "b_device": nid, "b_port": None, "b_kind": NodeKind.ENDPOINT.value, "b_name": nodes[nid]["name"],
              "b_chassis": m, "evidence": [base_ev], "status": st.value, "confidence": cf.value,
              "warnings": warn + ["DIRECT_ATTACHMENT_NOT_VERIFIED"], "conflicts": [], "members": [m], "behind_macs": [],
              "link_speed": None, "a_group": gid, "info": info}
        if gid:
            lk["group_ports"] = [cx.port_name((sid, q)) for q in mem]
        if m in multi_elsewhere:
            lk["status"], lk["confidence"] = Status.CONFLICT.value, Conf.LOW.value
            lk["conflicts"].append({"type": "MAC_ON_MULTIPLE_EDGE_UNITS", "detail": "MAC xuat hien o nhieu cong dau cuoi/nhom cong"})
        row = ls.get(m)
        if row is not None:
            lk["link_speed"] = {k: row.get(k) for k in ("speed_mbps", "group", "freshness", "attribution_kind", "source", "unknown_reason", "observed_at")}
            if row.get("speed_mbps") is not None and row.get("attribution_kind") == "SWITCH_PORT_SINGLE_MAC":
                names = {cx.port_name((sid, q)).lower() for q in mem}
                if (str(row.get("switch_name", "")).lower() != cx.inv[sid].name.lower()) or str(row.get("port_name", "")).lower() not in names:
                    lk["conflicts"].append({"type": "LINK_SPEED_PORT_MISMATCH",
                                            "detail": "Link Speed (B2b) gan thiet bi vao %s/%s, topology thay tai %s/%s" % (
                                                row.get("switch_name"), row.get("port_name"), cx.inv[sid].name, ",".join(sorted(names)))})
                    lk["status"], lk["confidence"] = Status.CONFLICT.value, Conf.LOW.value
        links[lk["link_id"]] = lk
        rec(m, "ATTACHED" if lk["status"] != Status.CONFLICT.value else "CONFLICT", link_id=lk["link_id"], status=lk["status"],
            confidence=lk["confidence"], sighting=sightings[0] if sightings else None)

    for m, plist in sorted(behind.items()):
        if m in endpoints:
            endpoints[m]["notes"].append("ALSO_SEEN_BEHIND_LINK_PORTS")
            continue
        rec(m, "UNPLACED_SEEN_ONLY_BEHIND_LINK", status=Status.UNKNOWN.value, confidence=Conf.NONE.value,
            note="chi thay tren cong lien ket (%s); khong xac dinh duoc cong dau cuoi" % ", ".join(
                "%s/%s" % (cx.inv[a].name, cx.port_name((a, b))) for a, b in sorted(set(plist))))
        for a, b in sorted(set(plist)):
            endpoints[m]["sightings"].append({"switch_id": a, "ifindex": b, "port": cx.port_name((a, b)), "group_id": None})
    # gan hang xom behind vao lien ket de truy vet
    for L in links.values():
        if L["kind"] in (LinkKind.SWITCH_TO_SWITCH.value, LinkKind.SWITCH_TO_ROUTER.value, LinkKind.SWITCH_TO_INTERMEDIATE.value) \
                and L["a_port"] is not None and L["b_kind"] != NodeKind.UNMANAGED_SWITCH.value:
            ends = [(L["a_device"], L["a_port"])] + ([(L["b_device"], L["b_port"])] if L["b_port"] is not None else [])
            L["behind_macs"] = sorted({m for m, pl in behind.items() if any(x in pl for x in ends)})
        L.setdefault("a_group", None)
        L.setdefault("info", [])

    unobserved: List[Dict[str, Any]] = []
    any_mac_ok = any(cx.mac_ok(s.switch_id) for s in inp.switches)
    seen_macs = set(endpoints)
    infra_known = set(cx.infra_mac) | lldp_chassis
    for r in discovery_rows:
        if r.get("status") not in ("ACTIVE", "LIKELY_IN_USE"):
            continue
        rm = r.get("macs", [])
        if not rm:
            unobserved.append({"ip": r["ip"], "macs": [], "reason": "NO_MAC", "status": Status.UNKNOWN.value})
        elif any(m in seen_macs or m in infra_known for m in rm):
            continue
        else:
            unobserved.append({"ip": r["ip"], "macs": list(rm), "status": Status.UNKNOWN.value,
                               "reason": "NOT_IN_ANY_READ_MAC_TABLE" if any_mac_ok else "NO_MAC_TABLE_READ"})

    notes = _graph_notes(cx, links)
    all_links = sorted(links.values(), key=lambda x: x["link_id"])
    for L in all_links:
        L["observed_at"] = min((e["observed_at"] for e in L["evidence"] if e.get("observed_at")), default=None)
        L["a_port_name"] = cx.port_name((L["a_device"], L["a_port"])) if L["a_port"] is not None else None
        L["b_port_name"] = cx.port_name((L["b_device"], L["b_port"])) if L["b_port"] is not None else None
    groups_out = []
    for g in inp.groups:
        lag_ok = all(cx.is_lag((g.switch_id, q)) for q in g.members) and len({cx.iface[(g.switch_id, q)].lag_id for q in g.members}) == 1
        groups_out.append({"group_id": g.group_id, "switch_id": g.switch_id, "label": g.label, "members": list(g.members),
                           "member_names": [cx.port_name((g.switch_id, q)) for q in g.members], "declared_by": "admin",
                           "kind": "ADMIN_DECLARED_PORT_GROUP", "lag_confirmed_by_switch": lag_ok,
                           "note": "Nhom cong logic do quan tri vien khai bao; MAC xuat hien tren nhieu thanh vien la binh thuong, "
                                   "khong phai MAC Move va khong phai bang chung loop. Khong suy ra LACP/LAG."})
    return {
        "nodes": sorted(nodes.values(), key=lambda n: n["node_id"]),
        "links": all_links,
        "ports": [ports[k] for k in sorted(ports)],
        "port_groups": groups_out,
        "endpoints": [endpoints[m] for m in sorted(endpoints)],
        "unobserved_endpoints": unobserved,
        "data_gaps": gaps,
        "conflicts": conflicts + [dict(c, link_id=L["link_id"]) for L in all_links for c in L["conflicts"]],
        "graph_notes": notes,
        "loop_assessment": {"state": "NOT_EVALUATED",
                            "note": "B3 khong danh gia loop. Nhieu MAC, nhieu duong lien ket, MAC o nhieu cong, topology thieu hoac du lieu "
                                    "mau thuan KHONG phai bang chung loop. Xem loop_prep.classify_loop_signals (chi chuan bi du lieu)."},
    }


def _graph_notes(cx: _Ctx, links: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    parent: Dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    extra: List[str] = []
    for L in sorted(links.values(), key=lambda x: x["link_id"]):
        if L["kind"] not in (LinkKind.SWITCH_TO_SWITCH.value, LinkKind.SWITCH_TO_ROUTER.value) or \
                L["status"] not in (Status.CONFIRMED.value, Status.LIKELY.value):
            continue
        ra, rb = find(L["a_device"]), find(L["b_device"])
        if ra == rb:
            extra.append(L["link_id"])
        else:
            parent[ra] = rb
    out = []
    if extra:
        out.append({"type": "REDUNDANT_PATH_OBSERVED", "links": extra,
                    "note": "Co duong lien ket du (chu trinh trong do thi). Day chi la dac diem cau truc, KHONG phai ket luan loop."})
    return out
