"""Gan toc do lien ket cho thiet bi (B2b). Ham thuan, khong I/O.

Dieu kien GAN toc do cho thiet bi (tat ca phai dung):
  0. TOAN BO switch thuoc pham vi lien quan da doc thanh cong bang MAC (switch ngoai pham vi khong bi yeu cau). Con switch lien quan
     chua doc duoc (loi doc, du lieu hong, thoi diem tuong lai) -> Unknown MAC_TABLE_NOT_READ (+ co PARTIAL_SWITCH_COVERAGE neu
     co switch khac doc duoc), KHONG gan va KHONG dung Agent de vuot qua.
  1. Thiet bi co DUNG MOT MAC (MAC chi la khoa tra cuu bang MAC cua switch; KHONG suy toc do tu MAC/IP/ARP/ping).
  2. Bang MAC cua switch doc thanh cong (mac_table_ok) trong lan doc moi nhat hop le.
  3. MAC xuat hien tren DUNG MOT cong co vai tro "access" (cac cong trunk/uplink/lag chi la cho xuat hien 'di ngang' va bi bo qua).
  4. Cong do chi co DUNG MOT MAC (dieu kien CAN, khong phai bang chung tuyet doi la noi truc tiep) va khong co lang gieng LLDP.
  5. Thiet bi khong phai thiet bi trung gian da biet (switch/AP...).
  6. Cong dang up va co toc do do duoc (ifHighSpeed, hoac ifSpeed khong bao hoa).
Khong dat dieu kien nao -> UNKNOWN kem ly do. Agent (toc do NIC do OS bao cao) chi duoc dung khi KHONG co du lieu switch
(NO_SWITCH_DATA / MAC_NOT_FOUND khi moi switch lien quan da doc xong); khong bao gio dung de vuot qua uplink/trunk/LAG/nhieu MAC/trung gian.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from lnm.modules.linkspeed.models import (Group, KIND_AGENT, KIND_SWITCH, LinkSpeedParams, Reason, SATURATED_IFSPEED,
                                          AgentRead, PortObs, SwitchRead, freshness, group_of, map_label)

_AGENT_FALLBACK = {Reason.NO_SWITCH_DATA, Reason.MAC_NOT_FOUND}   # KHONG gom MAC_TABLE_NOT_READ
_MAX_MBPS = 1_000_000   # 1 Tbps: tren muc nay coi la du lieu loi


def port_speed(p: PortObs) -> Tuple[Optional[int], Optional[str], Optional[Reason], List[str]]:
    """(toc do Mbps, nguon, ly do Unknown, co). Khong ep gia tri ve 10/100/1000."""
    flags: List[str] = []
    high = p.if_high_speed_mbps
    bps = p.if_speed_bps
    low: Optional[int] = None
    if bps is not None and bps > 0 and bps != SATURATED_IFSPEED:
        if bps % 1_000_000 != 0:
            if not high:
                return None, None, Reason.SPEED_INVALID, flags
        else:
            low = bps // 1_000_000
    if high:
        if high > _MAX_MBPS:
            return None, None, Reason.SPEED_INVALID, flags
        if low is not None and low != high and bps != SATURATED_IFSPEED:
            flags.append("SPEED_FIELDS_DISAGREE")
        return high, "switch:ifHighSpeed", None, flags
    if low is not None:
        if low > _MAX_MBPS:
            return None, None, Reason.SPEED_INVALID, flags
        return low, "switch:ifSpeed", None, flags
    return None, None, Reason.SPEED_UNAVAILABLE, flags


def _row(ip: str, mac: Optional[str], hostnames: Sequence[str]) -> Dict[str, Any]:
    return {"ip": ip, "mac": mac, "hostnames": list(hostnames), "speed_mbps": None, "group": Group.UNKNOWN.value,
            "source": None, "attribution_kind": None, "switch_id": None, "switch_name": None, "port_ifindex": None,
            "port_name": None, "observed_at": None, "unknown_reason": None, "flags": []}


def _unknown(row: Dict[str, Any], reason: Reason, observed_at: Optional[datetime] = None, sw: Optional[SwitchRead] = None,
             port: Optional[PortObs] = None) -> Dict[str, Any]:
    row["unknown_reason"] = reason.value
    if observed_at is not None:
        row["observed_at"] = observed_at.isoformat()
    if sw is not None:
        row["switch_id"], row["switch_name"] = sw.switch_id, sw.name
    if port is not None:
        row["port_ifindex"], row["port_name"] = port.ifindex, port.name
    return row


def attribute(ip: str, macs: Sequence[str], hostnames: Sequence[str], switches: Sequence[SwitchRead],
              agents: Sequence[AgentRead], intermediates: frozenset, params: LinkSpeedParams,
              unread_extra: int = 0) -> Dict[str, Any]:
    """`switches` la cac switch THUOC pham vi lien quan (da loc). `unread_extra`: so switch lien quan bi loai (hong/tuong lai),
    cung la switch chua doc duoc."""
    if len(macs) == 0:
        return _unknown(_row(ip, None, hostnames), Reason.NO_MAC)
    if len(macs) >= 2:
        return _unknown(_row(ip, None, hostnames), Reason.IP_CONFLICT_MULTI_MAC)
    mac = macs[0]
    row = _row(ip, mac, hostnames)
    if mac in intermediates:
        return _unknown(row, Reason.INTERMEDIATE_DEVICE)

    ok_sw = [s for s in switches if s.mac_table_ok]
    bad_sw = [s for s in switches if not s.mac_table_ok]
    if bad_sw or unread_extra > 0:
        # con switch lien quan chua doc thanh cong: khong the khang dinh thiet bi chi xuat hien tren mot cong -> Unknown, khong Agent
        if ok_sw:
            row["flags"].append("PARTIAL_SWITCH_COVERAGE")
        if bad_sw:
            latest = max(bad_sw, key=lambda s: s.observed_at)
            return _unknown(row, Reason.MAC_TABLE_NOT_READ, latest.observed_at, latest)
        return _unknown(row, Reason.MAC_TABLE_NOT_READ)
    result = _from_switches(row, mac, ok_sw, bad_sw, switches)
    if result["unknown_reason"] is not None and Reason(result["unknown_reason"]) in _AGENT_FALLBACK:
        mine = [a for a in agents if a.mac == mac]
        if mine:
            a = max(mine, key=lambda x: x.observed_at)
            if a.link_speed_mbps and 0 < a.link_speed_mbps <= _MAX_MBPS:
                keep_flags = result["flags"]
                row2 = _row(ip, mac, hostnames)
                row2.update({"speed_mbps": a.link_speed_mbps, "group": group_of(a.link_speed_mbps).value,
                             "source": "agent:os_link_speed", "attribution_kind": KIND_AGENT,
                             "observed_at": a.observed_at.isoformat(), "flags": keep_flags + ["AGENT_ONLY"]})
                return row2
    elif result["unknown_reason"] is None:
        mine = [a for a in agents if a.mac == mac and a.link_speed_mbps]
        if mine:
            a = max(mine, key=lambda x: x.observed_at)
            if a.link_speed_mbps != result["speed_mbps"]:
                result["flags"].append("SOURCES_DISAGREE")      # khong ghi de; ghi nhan de nguoi quan tri xem
    return result


def _from_switches(row: Dict[str, Any], mac: str, ok_sw: Sequence[SwitchRead], bad_sw: Sequence[SwitchRead],
                   all_sw: Sequence[SwitchRead]) -> Dict[str, Any]:
    if not all_sw:
        return _unknown(row, Reason.NO_SWITCH_DATA)
    if not ok_sw:
        latest = max(bad_sw, key=lambda s: s.observed_at)
        return _unknown(row, Reason.MAC_TABLE_NOT_READ, latest.observed_at, latest)
    sightings: List[Tuple[SwitchRead, PortObs]] = [(s, p) for s in ok_sw for p in s.ports if mac in p.macs]
    if not sightings:
        if bad_sw:                            # co the thiet bi nam tren switch chua doc duoc bang MAC
            latest_bad = max(bad_sw, key=lambda s: s.observed_at)
            return _unknown(row, Reason.MAC_TABLE_NOT_READ, latest_bad.observed_at, latest_bad)
        latest = max(ok_sw, key=lambda s: s.observed_at)
        return _unknown(row, Reason.MAC_NOT_FOUND, latest.observed_at)
    access = [(s, p) for s, p in sightings if p.role == "access"]
    unk = [(s, p) for s, p in sightings if p.role == "unknown"]
    transit = [(s, p) for s, p in sightings if p.role in ("trunk", "uplink", "lag")]
    if len(access) >= 2:
        s, p = access[0]
        return _unknown(row, Reason.MAC_ON_MULTIPLE_PORTS, max(x[0].observed_at for x in access))
    if not access:
        if unk:
            s, p = unk[0]
            return _unknown(row, Reason.PORT_ROLE_UNKNOWN, s.observed_at, s, p)
        for role, reason in (("trunk", Reason.PORT_ROLE_TRUNK), ("uplink", Reason.PORT_ROLE_UPLINK), ("lag", Reason.PORT_ROLE_LAG)):
            for s, p in transit:
                if p.role == role:
                    return _unknown(row, reason, s.observed_at, s, p)
        return _unknown(row, Reason.PORT_ROLE_UNKNOWN)       # khong the xay ra; phong ho
    s, p = access[0]
    if unk:                                   # con mot cong chua ro vai tro cung thay MAC: khong chac day la cong dau cuoi
        return _unknown(row, Reason.PORT_ROLE_UNKNOWN, s.observed_at, *unk[0])
    if p.lldp_known and p.lldp_neighbor:
        return _unknown(row, Reason.INTERMEDIATE_DEVICE, s.observed_at, s, p)
    if not p.lldp_known:                      # B8: UNKNOWN khong bao gio duoc coi la NO_NEIGHBOR
        return _unknown(row, Reason.LLDP_UNKNOWN, s.observed_at, s, p)
    if len(p.macs) != 1:
        return _unknown(row, Reason.PORT_MULTI_MAC, s.observed_at, s, p)
    if p.oper_status != "up":
        return _unknown(row, Reason.PORT_NOT_UP, s.observed_at, s, p)
    speed, source, reason, flags = port_speed(p)
    if reason is not None:
        return _unknown(row, reason, s.observed_at, s, p)
    row.update({"speed_mbps": speed, "group": group_of(speed).value, "source": source, "attribution_kind": KIND_SWITCH,
                "switch_id": s.switch_id, "switch_name": s.name, "port_ifindex": p.ifindex, "port_name": p.name,
                "observed_at": s.observed_at.isoformat()})
    row["flags"] = row["flags"] + flags
    return row
