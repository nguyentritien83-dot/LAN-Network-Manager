"""Adapter nguon du lieu Link Speed (B2b). CHI co FixtureAdapter doc du lieu mau. KHONG SNMP, KHONG Agent that.

Dinh dang du lieu mau (cung la thiet ke du lieu cho SNMP/Agent sau nay):
 {"switches":[{"switch_id","name","observed_at","mac_table_ok","ports":[
      {"ifindex","name","oper_status","if_speed_bps","if_high_speed_mbps","role","lldp_neighbor","macs":[...]}]}],
  "agents":[{"mac","observed_at","link_speed_mbps","nic_name"}],
  "intermediate_macs":[...]}
 - Truong la (vd. bo dem luu luong in_octets) hoac truong nhay cam (community, password...) -> nguon bi loai/tu choi.
 - Khong co khoa "community": SNMPv3 authPriv chi duoc thiet ke o giai doan rieng duoc duyet.
"""
from __future__ import annotations

import abc
import ipaddress
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from lnm.core.logging_setup import is_sensitive_key
from lnm.modules.discovery.models import normalize_mac, parse_aware
from lnm.modules.linkspeed.models import (AgentRead, LinkSpeedError, OPER, PortObs, ROLES, SpeedInput, SwitchRead)

_SW_KEYS = {"switch_id", "name", "observed_at", "mac_table_ok", "ports", "scope_cidrs"}
_SW_REQUIRED = {"switch_id", "name", "observed_at", "mac_table_ok", "ports"}
_PORT_KEYS = {"ifindex", "name", "oper_status", "if_speed_bps", "if_high_speed_mbps", "role", "lldp_neighbor", "macs"}
_AGENT_KEYS = {"mac", "observed_at", "link_speed_mbps", "nic_name"}
_TOP_KEYS = {"switches", "agents", "intermediate_macs", "note"}


class SpeedAdapter(abc.ABC):
    """Lop con phai co `name` (str) va `requires_network` (bool)."""

    @abc.abstractmethod
    def read(self) -> SpeedInput:
        raise NotImplementedError


def _find_sensitive(obj: Any) -> Optional[str]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if is_sensitive_key(k):
                return str(k)
            r = _find_sensitive(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_sensitive(v)
            if r:
                return r
    return None


def _int_or_none(v: Any, where: str) -> Optional[int]:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ValueError("%s phai la so nguyen khong am" % where)
    return v


def _port(d: Any) -> PortObs:
    if not isinstance(d, dict) or set(d) - _PORT_KEYS or not {"ifindex", "name", "oper_status", "role", "macs"} <= set(d):
        raise ValueError("cong sai cau truc hoac co truong la")
    ifindex = d["ifindex"]
    if isinstance(ifindex, bool) or not isinstance(ifindex, int) or ifindex < 1:
        raise ValueError("ifindex khong hop le")
    if not isinstance(d["name"], str) or not d["name"].strip() or len(d["name"]) > 64 or any(ord(c) < 32 for c in d["name"]):
        raise ValueError("ten cong khong hop le")
    if d["oper_status"] not in OPER or d["role"] not in ROLES:
        raise ValueError("oper_status/role khong hop le")
    # B8: LLDP ba trang thai. true = co neighbor; false = DA doc va khong co neighbor; thieu/null = UNKNOWN.
    lldp_known = "lldp_neighbor" in d and d["lldp_neighbor"] is not None
    ln = d["lldp_neighbor"] if lldp_known else False
    if not isinstance(ln, bool):
        raise ValueError("lldp_neighbor phai la true/false (hoac null/bo trong = chua doc duoc)")
    if not isinstance(d["macs"], list):
        raise ValueError("macs phai la danh sach")
    macs = []
    for m in d["macs"]:
        n = normalize_mac(m)
        if n is None:
            raise ValueError("MAC khong hop le trong bang MAC")
        macs.append(n)
    return PortObs(ifindex, d["name"].strip(), d["oper_status"], _int_or_none(d.get("if_speed_bps"), "if_speed_bps"),
                   _int_or_none(d.get("if_high_speed_mbps"), "if_high_speed_mbps"), d["role"], ln, tuple(sorted(set(macs))), lldp_known)


def _scope(v: Any) -> Optional[tuple]:
    """scope_cidrs: None (khong khai bao) hoac danh sach CIDR hop le (khong rong). Sai -> ValueError."""
    if v is None:
        return None
    if not isinstance(v, list) or not v:
        raise ValueError("scope_cidrs phai la danh sach CIDR khong rong")
    out = []
    for c in v:
        try:
            out.append(str(ipaddress.ip_network(c, strict=True)))
        except (ValueError, TypeError):
            raise ValueError("scope_cidrs co CIDR khong hop le")
        if not isinstance(c, str) or ":" in c:
            raise ValueError("scope_cidrs chi nhan IPv4 dang chuoi")
    return tuple(out)


def _raw_scope(s: Any) -> Optional[tuple]:
    """Pham vi cua switch HONG: doc duoc thi dung, khong doc duoc -> None (coi nhu thuoc pham vi, an toan)."""
    try:
        return _scope(s.get("scope_cidrs")) if isinstance(s, dict) else None
    except (ValueError, TypeError):
        return None


def _switch(d: Any) -> SwitchRead:
    if not isinstance(d, dict) or set(d) - _SW_KEYS or not _SW_REQUIRED <= set(d):
        raise ValueError("switch sai cau truc hoac co truong la")
    if not isinstance(d["switch_id"], str) or not d["switch_id"].strip() or not isinstance(d["name"], str):
        raise ValueError("switch_id/name khong hop le")
    if not isinstance(d["mac_table_ok"], bool) or not isinstance(d["ports"], list):
        raise ValueError("mac_table_ok/ports khong hop le")
    ports = [_port(p) for p in d["ports"]]
    if len({p.ifindex for p in ports}) != len(ports):
        raise ValueError("ifindex trung trong cung switch")
    return SwitchRead(d["switch_id"].strip(), d["name"].strip(), parse_aware(d["observed_at"]), d["mac_table_ok"], tuple(ports),
                      _scope(d.get("scope_cidrs")))


def _agent(d: Any) -> AgentRead:
    if not isinstance(d, dict) or set(d) - _AGENT_KEYS or not {"mac", "observed_at", "link_speed_mbps"} <= set(d):
        raise ValueError("agent sai cau truc hoac co truong la")
    mac = normalize_mac(d["mac"])
    if mac is None:
        raise ValueError("MAC agent khong hop le")
    nic = d.get("nic_name", "")
    if not isinstance(nic, str) or len(nic) > 64:
        raise ValueError("nic_name khong hop le")
    return AgentRead(mac, parse_aware(d["observed_at"]), _int_or_none(d["link_speed_mbps"], "link_speed_mbps"), nic)


def parse_source(data: Any, name: str = "fixture", requires_network: bool = False) -> SpeedInput:
    """Phan tich du lieu nguon. Muc hong bi LOAI va ghi vao `problems` (khong the tro thanh bang chung)."""
    if not isinstance(data, dict) or set(data) - _TOP_KEYS:
        raise LinkSpeedError("du lieu nguon Link Speed sai cau truc")
    bad = _find_sensitive(data)
    if bad:
        raise LinkSpeedError("du lieu nguon khong duoc chua truong nhay cam: %s" % bad)
    out = SpeedInput(adapter_name=name, requires_network=requires_network)
    seen = set()
    for i, s in enumerate(data.get("switches", [])):
        try:
            sw = _switch(s)
            if sw.switch_id in seen:
                raise ValueError("switch_id trung")
            seen.add(sw.switch_id)
            out.switches.append(sw)
        except (ValueError, TypeError) as e:
            out.problems.append("switches[%d] bi loai: %s" % (i, e))
            out.invalid_switches.append(_raw_scope(s))
    for i, a in enumerate(data.get("agents", [])):
        try:
            out.agents.append(_agent(a))
        except (ValueError, TypeError) as e:
            out.problems.append("agents[%d] bi loai: %s" % (i, e))
    inter = set()
    for m in data.get("intermediate_macs", []):
        n = normalize_mac(m)
        if n is None:
            out.problems.append("intermediate_macs co MAC khong hop le")
        else:
            inter.add(n)
    out.intermediate_macs = frozenset(inter)
    return out


class FixtureSpeedAdapter(SpeedAdapter):
    """Doc du lieu mau tu dict/tep. KHONG mo ket noi."""

    name = "fixture"
    requires_network = False

    def __init__(self, data: Dict[str, Any]):
        self._data = data

    @classmethod
    def from_file(cls, path: str) -> "FixtureSpeedAdapter":
        with open(path, "r", encoding="utf-8-sig") as f:
            return cls(json.load(f))

    def read(self) -> SpeedInput:
        return parse_source(self._data, self.name, self.requires_network)
