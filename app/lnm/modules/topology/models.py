"""Kieu du lieu Topology (B3). Chi bieu dien QUAN HE CO BANG CHUNG giua thiet bi/cong; khong suy dien khi thieu bang chung.

Trang thai quan he:  CONFIRMED (da xac nhan) | LIKELY (co kha nang) | INSUFFICIENT_EVIDENCE (chua du bang chung)
                     | CONFLICT (co mau thuan) | UNKNOWN (khong xac dinh)
Vai tro cong: ACCESS | TRUNK | UPLINK | LAG | UNKNOWN. UPLINK = cong co lien ket toi thiet bi ha tang khac (CHUA xac dinh huong len/xuong).
LAG chi khi CHINH SWITCH xac nhan (lag_id); nhom cong do quan tri vien khai bao (ADMIN_PORT_GROUP) la khai niem KHAC, khong suy ra LAG.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field, fields
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from lnm.core.errors import LnmError
from lnm.core.logging_setup import is_sensitive_key


class TopologyError(LnmError):
    """Loi chung cua Topology."""


class Status(str, enum.Enum):
    CONFIRMED = "CONFIRMED"
    LIKELY = "LIKELY"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    CONFLICT = "CONFLICT"
    UNKNOWN = "UNKNOWN"


class Conf(str, enum.Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NONE = "NONE"


class Role(str, enum.Enum):
    ACCESS = "ACCESS"
    TRUNK = "TRUNK"
    UPLINK = "UPLINK"
    LAG = "LAG"
    UNKNOWN = "UNKNOWN"


class LinkKind(str, enum.Enum):
    SWITCH_TO_SWITCH = "SWITCH_TO_SWITCH"
    SWITCH_TO_ROUTER = "SWITCH_TO_ROUTER"
    SWITCH_TO_ENDPOINT = "SWITCH_TO_ENDPOINT"
    SWITCH_TO_INTERMEDIATE = "SWITCH_TO_INTERMEDIATE"          # thiet bi trung gian (da khai bao / thay qua LLDP)
    SWITCH_TO_UNKNOWN_BRANCH = "SWITCH_TO_UNKNOWN_BRANCH"      # nhanh chua xac dinh: >=2 MAC, khong biet thiet bi trung gian
    INTERMEDIATE_TO_ENDPOINT = "INTERMEDIATE_TO_ENDPOINT"


class NodeKind(str, enum.Enum):
    SWITCH = "SWITCH"
    ROUTER = "ROUTER"
    INFRA_OTHER = "INFRA_OTHER"
    ENDPOINT = "ENDPOINT"
    UNMANAGED_SWITCH = "UNMANAGED_SWITCH"       # chi khi quan tri vien khai bao
    DISCOVERED_DEVICE = "DISCOVERED_DEVICE"     # thay qua LLDP nhung khong co trong danh muc
    UNKNOWN_BRANCH = "UNKNOWN_BRANCH"


OPER = ("up", "down", "unknown")
VLAN_MODES = (None, "access", "trunk")
INFRA_KINDS = ("switch", "router", "ap", "other_infra")
ADMIN_ROLES = ("access", "trunk", "uplink")
STATUS_VALUES = {s.value for s in Status}
CONF_VALUES = {c.value for c in Conf}
ROLE_VALUES = {r.value for r in Role}


@dataclass(frozen=True)
class TopologyParams:
    stale_after_minutes: int = 15
    history_keep: int = 30
    clock_skew_minutes: int = 5
    max_macs_per_switch: int = 20000

    def __post_init__(self) -> None:
        for f in fields(self):
            v = getattr(self, f.name)
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise TopologyError("tham so %s phai la so nguyen duong" % f.name)

    @classmethod
    def from_dict(cls, d: Any) -> "TopologyParams":
        if not isinstance(d, dict):
            raise TopologyError("tham so phai la doi tuong")
        allowed = {f.name for f in fields(cls)}
        for k in d:
            if is_sensitive_key(k):
                raise TopologyError("tham so khong duoc chua truong nhay cam: %s" % k)
            if k not in allowed:
                raise TopologyError("tham so khong ho tro: %s" % k)
        return cls(**d)

    def to_dict(self) -> Dict[str, int]:
        return {f.name: getattr(self, f.name) for f in fields(self)}


@dataclass(frozen=True)
class InvDevice:
    device_id: str
    name: str
    kind: str                 # switch | router | ap | other_infra
    macs: Tuple[str, ...]


@dataclass(frozen=True)
class Iface:
    ifindex: int
    name: str
    oper_status: str
    vlan_mode: Optional[str]
    lag_id: Optional[int]
    label: Optional[str]


@dataclass(frozen=True)
class Neighbor:
    local_ifindex: int
    chassis_mac: str
    port_id: str
    sys_name: str


@dataclass(frozen=True)
class MacEntry:
    ifindex: int
    mac: str
    vlan: Optional[int]


@dataclass(frozen=True)
class SwitchData:
    switch_id: str
    observed_at: datetime
    ifaces: Tuple[Iface, ...]
    lldp_read_ok: Optional[bool]               # None = khong cung cap nguon nay
    neighbors: Tuple[Neighbor, ...]
    mac_read_ok: Optional[bool]
    mac_entries: Tuple[MacEntry, ...]


@dataclass(frozen=True)
class AdminRole:
    switch_id: str
    ifindex: int
    role: str


@dataclass(frozen=True)
class AdminGroup:
    group_id: str
    switch_id: str
    members: Tuple[int, ...]
    label: str


@dataclass(frozen=True)
class AdminSegment:
    segment_id: str
    name: str
    switch_id: str
    ifindex: int


@dataclass
class TopologyInput:
    adapter_name: str
    requires_network: bool
    devices: List[InvDevice] = field(default_factory=list)
    switches: List[SwitchData] = field(default_factory=list)
    roles: List[AdminRole] = field(default_factory=list)
    groups: List[AdminGroup] = field(default_factory=list)
    segments: List[AdminSegment] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    duplicates_removed: int = 0
    dropped_switch_ids: List[Optional[str]] = field(default_factory=list)
