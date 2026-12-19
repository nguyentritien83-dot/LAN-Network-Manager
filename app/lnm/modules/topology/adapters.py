"""Adapter nguon du lieu Topology (B3). CHI co FixtureAdapter doc du lieu mau. KHONG SNMP/LLDP/ARP/ICMP that, KHONG mang.

Dinh dang du lieu mau (cung la thiet ke du lieu cho cac nguon that sau nay):
 {"devices":[{"device_id","name","kind":"switch|router|ap|other_infra","macs":[...]}],      # danh muc thiet bi ha tang (MAC chassis)
  "switches":[{"switch_id","observed_at",
      "interfaces":[{"ifindex","name","oper_status","vlan_mode","lag_id","label"}],
      "lldp":{"read_ok","neighbors":[{"local_ifindex","chassis_mac","port_id","sys_name"}]},
      "mac_table":{"read_ok","entries":[{"ifindex","mac","vlan"}]}}],
  "admin":{"port_roles":[{"switch_id","ifindex","role"}],
           "port_groups":[{"group_id","switch_id","members":[...],"label"}],
           "unmanaged_segments":[{"segment_id","name","switch_id","ifindex"}]}}
 - Thieu "lldp"/"mac_table" = khong co nguon do (khoang trong du lieu), KHONG phai "khong co hang xom".
 - Moi muc hong -> BI LOAI va ghi vao `problems` (mot switch hong bi loai nguyen switch). Truong nhay cam -> tu choi ca nguon.
 - Muc trung lap giong het bi gop (dem o duplicates_removed); trung khoa nhung noi dung khac -> loai muc do.
"""
from __future__ import annotations

import abc
import json
from typing import Any, Dict, List, Optional, Set, Tuple

from lnm.core.logging_setup import is_sensitive_key
from lnm.modules.discovery.models import normalize_mac, parse_aware
from lnm.modules.topology.models import (ADMIN_ROLES, AdminGroup, AdminRole, AdminSegment, INFRA_KINDS, Iface, InvDevice,
                                         MacEntry, Neighbor, OPER, SwitchData, TopologyError, TopologyInput, VLAN_MODES)

_TOP = {"devices", "switches", "admin", "note"}
_DEV = {"device_id", "name", "kind", "macs"}
_SW = {"switch_id", "observed_at", "interfaces", "lldp", "mac_table"}
_IF = {"ifindex", "name", "oper_status", "vlan_mode", "lag_id", "label"}
_NB = {"local_ifindex", "chassis_mac", "port_id", "sys_name"}
_ME = {"ifindex", "mac", "vlan"}
_ADMIN = {"port_roles", "port_groups", "unmanaged_segments"}


class TopologyAdapter(abc.ABC):
    """Lop con phai co `name` (str) va `requires_network` (bool)."""

    @abc.abstractmethod
    def read(self) -> TopologyInput:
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


def _id(v: Any, what: str) -> str:
    if not isinstance(v, str) or not v.strip() or len(v) > 64 or any(ord(c) < 32 for c in v):
        raise ValueError("%s khong hop le" % what)
    return v.strip()


def _posint(v: Any, what: str, hi: int = 10 ** 9) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= hi:
        raise ValueError("%s khong hop le" % what)
    return v


def _text(v: Any, what: str, allow_none: bool = False) -> Optional[str]:
    if v is None and allow_none:
        return None
    if not isinstance(v, str) or len(v) > 128 or any(ord(c) < 32 for c in v):
        raise ValueError("%s khong hop le" % what)
    return v.strip()


def _mac(v: Any, what: str) -> str:
    m = normalize_mac(v)
    if m is None:
        raise ValueError("%s: MAC khong hop le" % what)
    return m


def _dev(d: Any) -> InvDevice:
    if not isinstance(d, dict) or set(d) != _DEV:
        raise ValueError("thiet bi sai cau truc")
    if d["kind"] not in INFRA_KINDS:
        raise ValueError("kind khong hop le")
    if not isinstance(d["macs"], list) or not 1 <= len(d["macs"]) <= 16:
        raise ValueError("macs phai la danh sach 1..16 MAC")
    return InvDevice(_id(d["device_id"], "device_id"), _text(d["name"], "name") or "", d["kind"],
                     tuple(sorted({_mac(m, "device") for m in d["macs"]})))


def _switch(d: Any) -> Tuple[SwitchData, int]:
    dup = 0
    if not isinstance(d, dict) or set(d) - _SW or not {"switch_id", "observed_at", "interfaces"} <= set(d):
        raise ValueError("switch sai cau truc hoac co truong la")
    sid = _id(d["switch_id"], "switch_id")
    at = parse_aware(d["observed_at"])
    if not isinstance(d["interfaces"], list) or not d["interfaces"]:
        raise ValueError("interfaces phai la danh sach khong rong")
    ifaces: Dict[int, Iface] = {}
    names: Set[str] = set()
    for x in d["interfaces"]:
        if not isinstance(x, dict) or set(x) - _IF or not {"ifindex", "name", "oper_status"} <= set(x):
            raise ValueError("interface sai cau truc hoac co truong la")
        idx = _posint(x["ifindex"], "ifindex")
        nm = _id(x["name"], "ten cong")
        if x["oper_status"] not in OPER or x.get("vlan_mode") not in VLAN_MODES:
            raise ValueError("oper_status/vlan_mode khong hop le")
        lag = x.get("lag_id")
        lag = None if lag is None else _posint(lag, "lag_id")
        it = Iface(idx, nm, x["oper_status"], x.get("vlan_mode"), lag, _text(x.get("label"), "label", True))
        if idx in ifaces or nm.lower() in names:
            raise ValueError("ifindex/ten cong trung trong cung switch")
        ifaces[idx] = it
        names.add(nm.lower())
    lldp_ok: Optional[bool] = None
    nbs: List[Neighbor] = []
    if "lldp" in d and d["lldp"] is not None:
        L = d["lldp"]
        if not isinstance(L, dict) or set(L) != {"read_ok", "neighbors"} or not isinstance(L["read_ok"], bool) \
                or not isinstance(L["neighbors"], list):
            raise ValueError("lldp sai cau truc")
        lldp_ok = L["read_ok"]
        if not lldp_ok and L["neighbors"]:
            raise ValueError("lldp read_ok=false nhung co hang xom")
        seen: Set[Neighbor] = set()
        for n in L["neighbors"]:
            if not isinstance(n, dict) or set(n) != _NB:
                raise ValueError("hang xom LLDP sai cau truc")
            li = _posint(n["local_ifindex"], "local_ifindex")
            if li not in ifaces:
                raise ValueError("hang xom LLDP tro toi cong khong ton tai")
            nb = Neighbor(li, _mac(n["chassis_mac"], "chassis"), _id(n["port_id"], "port_id"), _text(n["sys_name"], "sys_name") or "")
            if nb in seen:
                dup += 1
            else:
                seen.add(nb)
                nbs.append(nb)
    mac_ok: Optional[bool] = None
    ents: List[MacEntry] = []
    if "mac_table" in d and d["mac_table"] is not None:
        T = d["mac_table"]
        if not isinstance(T, dict) or set(T) != {"read_ok", "entries"} or not isinstance(T["read_ok"], bool) \
                or not isinstance(T["entries"], list):
            raise ValueError("mac_table sai cau truc")
        mac_ok = T["read_ok"]
        if not mac_ok and T["entries"]:
            raise ValueError("mac_table read_ok=false nhung co muc")
        seen2: Set[MacEntry] = set()
        for e in T["entries"]:
            if not isinstance(e, dict) or set(e) != _ME:
                raise ValueError("muc bang MAC sai cau truc")
            ix = _posint(e["ifindex"], "ifindex")
            if ix not in ifaces:
                raise ValueError("muc bang MAC tro toi cong khong ton tai")
            vlan = e["vlan"]
            if vlan is not None:
                vlan = _posint(vlan, "vlan", 4094)
            me = MacEntry(ix, _mac(e["mac"], "bang MAC"), vlan)
            if me in seen2:
                dup += 1
            else:
                seen2.add(me)
                ents.append(me)
    return SwitchData(sid, at, tuple(sorted(ifaces.values(), key=lambda i: i.ifindex)), lldp_ok, tuple(nbs), mac_ok, tuple(ents)), dup


def parse_source(data: Any, name: str = "fixture", requires_network: bool = False, max_macs: int = 20000) -> TopologyInput:
    if not isinstance(data, dict) or set(data) - _TOP:
        raise TopologyError("du lieu nguon Topology sai cau truc")
    bad = _find_sensitive(data)
    if bad:
        raise TopologyError("du lieu nguon khong duoc chua truong nhay cam: %s" % bad)
    for k in ("devices", "switches"):
        if not isinstance(data.get(k, []), list):
            raise TopologyError("'%s' phai la danh sach" % k)
    out = TopologyInput(adapter_name=name, requires_network=requires_network)
    ids: Set[str] = set()
    macs_owner: Dict[str, str] = {}
    for i, d in enumerate(data.get("devices", []) or []):
        try:
            dv = _dev(d)
            if dv.device_id in ids:
                raise ValueError("device_id trung")
            clash = [m for m in dv.macs if m in macs_owner]
            if clash:
                raise ValueError("MAC chassis trung voi thiet bi %s" % macs_owner[clash[0]])
            ids.add(dv.device_id)
            for m in dv.macs:
                macs_owner[m] = dv.device_id
            out.devices.append(dv)
        except (ValueError, TypeError) as e:
            out.problems.append("devices[%d] bi loai: %s" % (i, e))
    inv = {d.device_id: d for d in out.devices}
    seen_sw: Set[str] = set()
    for i, s in enumerate(data.get("switches", []) or []):
        try:
            sd, dup = _switch(s)
            if sd.switch_id in seen_sw:
                raise ValueError("switch_id trung")
            if sd.switch_id not in inv or inv[sd.switch_id].kind not in ("switch", "router"):
                raise ValueError("switch_id khong co trong danh muc thiet bi (switch/router)")
            if len(sd.mac_entries) > max_macs:
                raise ValueError("bang MAC vuot gioi han %d" % max_macs)
            seen_sw.add(sd.switch_id)
            out.duplicates_removed += dup
            out.switches.append(sd)
        except (ValueError, TypeError) as e:
            out.problems.append("switches[%d] bi loai: %s" % (i, e))
            out.dropped_switch_ids.append(s.get("switch_id") if isinstance(s, dict) and isinstance(s.get("switch_id"), str) else None)
    adm = data.get("admin") or {}
    if not isinstance(adm, dict) or set(adm) - _ADMIN:
        raise TopologyError("khoi admin sai cau truc")
    swd = {s.switch_id: s for s in out.switches}
    ports = {(s.switch_id, i.ifindex) for s in out.switches for i in s.ifaces}
    roles: Dict[Tuple[str, int], str] = {}
    bad_roles: Set[Tuple[str, int]] = set()
    for i, r in enumerate(adm.get("port_roles", []) or []):
        try:
            if not isinstance(r, dict) or set(r) != {"switch_id", "ifindex", "role"} or r["role"] not in ADMIN_ROLES:
                raise ValueError("sai cau truc hoac vai tro khong hop le (chi access/trunk/uplink)")
            k = (_id(r["switch_id"], "switch_id"), _posint(r["ifindex"], "ifindex"))
            if k not in ports:
                raise ValueError("cong khong ton tai trong du lieu switch hop le")
            if k in roles and roles[k] != r["role"]:
                bad_roles.add(k)
                raise ValueError("khai bao vai tro mau thuan cho cung mot cong")
            roles[k] = r["role"]
        except (ValueError, TypeError) as e:
            out.problems.append("admin.port_roles[%d] bi loai: %s" % (i, e))
    for k in bad_roles:
        roles.pop(k, None)
    out.roles = [AdminRole(k[0], k[1], v) for k, v in sorted(roles.items())]
    gids: Set[str] = set()
    in_group: Dict[Tuple[str, int], str] = {}
    for i, g in enumerate(adm.get("port_groups", []) or []):
        try:
            if not isinstance(g, dict) or set(g) != {"group_id", "switch_id", "members", "label"}:
                raise ValueError("nhom cong sai cau truc")
            gid, sid = _id(g["group_id"], "group_id"), _id(g["switch_id"], "switch_id")
            if gid in gids:
                raise ValueError("group_id trung")
            if not isinstance(g["members"], list) or len(g["members"]) < 2:
                raise ValueError("nhom can >=2 cong")
            mem = tuple(sorted({_posint(m, "member") for m in g["members"]}))
            if len(mem) != len(g["members"]) or len(mem) < 2:
                raise ValueError("cong thanh vien trung")
            if any((sid, m) not in ports for m in mem):
                raise ValueError("cong thanh vien khong ton tai")
            if any((sid, m) in in_group for m in mem):
                raise ValueError("cong thuoc hai nhom")
            gids.add(gid)
            for m in mem:
                in_group[(sid, m)] = gid
            out.groups.append(AdminGroup(gid, sid, mem, _text(g["label"], "label") or ""))
        except (ValueError, TypeError) as e:
            out.problems.append("admin.port_groups[%d] bi loai: %s" % (i, e))
    sids: Set[str] = set()
    seg_port: Dict[Tuple[str, int], str] = {}
    for i, sgm in enumerate(adm.get("unmanaged_segments", []) or []):
        try:
            if not isinstance(sgm, dict) or set(sgm) != {"segment_id", "name", "switch_id", "ifindex"}:
                raise ValueError("phan doan sai cau truc")
            seg = AdminSegment(_id(sgm["segment_id"], "segment_id"), _text(sgm["name"], "name") or "",
                               _id(sgm["switch_id"], "switch_id"), _posint(sgm["ifindex"], "ifindex"))
            k = (seg.switch_id, seg.ifindex)
            if seg.segment_id in sids:
                raise ValueError("segment_id trung")
            if k not in ports:
                raise ValueError("cong khong ton tai")
            if k in in_group:
                raise ValueError("cong thuoc nhom cong")
            if k in seg_port:
                raise ValueError("hai phan doan tren cung mot cong")
            sids.add(seg.segment_id)
            seg_port[k] = seg.segment_id
            out.segments.append(seg)
        except (ValueError, TypeError) as e:
            out.problems.append("admin.unmanaged_segments[%d] bi loai: %s" % (i, e))
    return out


class FixtureTopologyAdapter(TopologyAdapter):
    """Doc du lieu mau tu dict/tep. KHONG mo ket noi."""

    name = "fixture"
    requires_network = False

    def __init__(self, data: Dict[str, Any]):
        self._data = data

    @classmethod
    def from_file(cls, path: str) -> "FixtureTopologyAdapter":
        with open(path, "r", encoding="utf-8-sig") as f:
            return cls(json.load(f))

    def read(self) -> TopologyInput:
        return parse_source(self._data, self.name, self.requires_network)
