"""Kieu du lieu cua Link Speed (B2b): TOC DO LIEN KET (Mbps) cua mot thiet bi/cong.

TACH BIET voi Traffic Usage (luu luong Download/Upload):
 - Link Speed = toc do danh dinh cua lien ket vat ly (10/100/1000/...). Khong co byte, octet, rx/tx, % su dung.
 - Traffic Usage (sau nay) la module/kho RIENG; chi noi voi Link Speed qua khoa cong (switch_id, if_index) da luu san.
Nguyen tac: toc do CHI lay tu nguon do duoc (cong switch / bao cao OS cua Agent), khong bao gio suy ra tu IP, ARP, ping hay MAC.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field, fields
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from lnm.core.errors import LnmError
from lnm.core.logging_setup import is_sensitive_key


class LinkSpeedError(LnmError):
    """Loi chung cua Link Speed."""


class Group(str, enum.Enum):
    G10 = "10"
    G100 = "100"
    G1000 = "1000"
    OTHER = "OTHER"       # "Khac": 2500, 10000, bat ky gia tri khac (khong ep ve 1000)
    UNKNOWN = "UNKNOWN"


GROUP_LABEL_VI = {"10": "10 Mbps", "100": "100 Mbps", "1000": "1000 Mbps", "OTHER": "Khác", "UNKNOWN": "Unknown"}


class Reason(str, enum.Enum):
    """Ly do Unknown."""
    NO_MAC = "NO_MAC"
    IP_CONFLICT_MULTI_MAC = "IP_CONFLICT_MULTI_MAC"
    NO_SWITCH_DATA = "NO_SWITCH_DATA"
    MAC_TABLE_NOT_READ = "MAC_TABLE_NOT_READ"
    MAC_NOT_FOUND = "MAC_NOT_FOUND"
    MAC_ON_MULTIPLE_PORTS = "MAC_ON_MULTIPLE_PORTS"
    PORT_MULTI_MAC = "PORT_MULTI_MAC"
    PORT_ROLE_TRUNK = "PORT_ROLE_TRUNK"
    PORT_ROLE_UPLINK = "PORT_ROLE_UPLINK"
    PORT_ROLE_LAG = "PORT_ROLE_LAG"
    PORT_ROLE_UNKNOWN = "PORT_ROLE_UNKNOWN"
    INTERMEDIATE_DEVICE = "INTERMEDIATE_DEVICE"
    PORT_NOT_UP = "PORT_NOT_UP"
    SPEED_UNAVAILABLE = "SPEED_UNAVAILABLE"
    SPEED_INVALID = "SPEED_INVALID"
    LLDP_UNKNOWN = "LLDP_UNKNOWN"          # B8: LLDP khong doc duoc / thieu / khong day du -> KHONG duoc coi la "khong co neighbor"


ROLES = ("access", "trunk", "uplink", "lag", "unknown")
OPER = ("up", "down", "unknown")
KIND_SWITCH = "SWITCH_PORT_SINGLE_MAC"
KIND_AGENT = "AGENT_OS_REPORTED"
SATURATED_IFSPEED = 4294967295   # ifSpeed bao hoa (32 bit): khong dung duoc, phai dung ifHighSpeed


def group_of(speed_mbps: Optional[int]) -> Group:
    if speed_mbps is None:
        return Group.UNKNOWN
    if speed_mbps == 10:
        return Group.G10
    if speed_mbps == 100:
        return Group.G100
    if speed_mbps == 1000:
        return Group.G1000
    return Group.OTHER


def map_label(speed_mbps: Optional[int], stale: bool = False) -> str:
    """Nhan ngan cho ban do/UI (chi la du lieu, B2b khong co UI)."""
    if speed_mbps is None:
        return "Unknown"
    if speed_mbps >= 1000 and speed_mbps % 1000 == 0:
        s = "%d Gbps" % (speed_mbps // 1000)
    elif speed_mbps > 1000:
        s = ("%.1f Gbps" % (speed_mbps / 1000.0)).replace(".0 ", " ")
    else:
        s = "%d Mbps" % speed_mbps
    return s + (" (cũ)" if stale else "")


@dataclass(frozen=True)
class LinkSpeedParams:
    stale_after_minutes: int = 15      # du lieu cu hon nguong nay bi danh dau STALE
    history_keep: int = 30
    clock_skew_minutes: int = 5        # thoi diem nguon lech tuong lai qua muc nay -> nguon bi loai

    def __post_init__(self) -> None:
        for f in fields(self):
            v = getattr(self, f.name)
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise LinkSpeedError("tham so %s phai la so nguyen duong" % f.name)

    @classmethod
    def from_dict(cls, d: Any) -> "LinkSpeedParams":
        if not isinstance(d, dict):
            raise LinkSpeedError("tham so phai la doi tuong")
        allowed = {f.name for f in fields(cls)}
        for k in d:
            if is_sensitive_key(k):
                raise LinkSpeedError("tham so khong duoc chua truong nhay cam: %s" % k)
            if k not in allowed:
                raise LinkSpeedError("tham so khong ho tro: %s" % k)
        return cls(**d)

    def to_dict(self) -> Dict[str, int]:
        return {f.name: getattr(self, f.name) for f in fields(self)}


@dataclass(frozen=True)
class PortObs:
    ifindex: int
    name: str
    oper_status: str
    if_speed_bps: Optional[int]
    if_high_speed_mbps: Optional[int]
    role: str
    lldp_neighbor: bool
    macs: Tuple[str, ...]
    lldp_known: bool = True   # B8: False = LLDP khong doc duoc/thieu (UNKNOWN); lldp_neighbor khi do khong co y nghia


@dataclass(frozen=True)
class SwitchRead:
    switch_id: str
    name: str
    observed_at: datetime
    mac_table_ok: bool
    ports: Tuple[PortObs, ...]
    scope_cidrs: Optional[Tuple[str, ...]] = None   # None = phuc vu moi subnet cua lan chay; co gia tri = chi cac subnet nay


@dataclass(frozen=True)
class AgentRead:
    mac: str
    observed_at: datetime
    link_speed_mbps: Optional[int]
    nic_name: str


@dataclass
class SpeedInput:
    adapter_name: str
    requires_network: bool
    switches: List[SwitchRead] = field(default_factory=list)
    agents: List[AgentRead] = field(default_factory=list)
    intermediate_macs: frozenset = frozenset()
    problems: List[str] = field(default_factory=list)
    # switch bi loai vi hong cau truc: van la switch "chua doc duoc" neu thuoc pham vi (scope None = chua ro = coi nhu thuoc)
    invalid_switches: List[Optional[Tuple[str, ...]]] = field(default_factory=list)


def freshness(observed_at: Optional[datetime], now: datetime, params: LinkSpeedParams) -> str:
    """CURRENT / STALE / NONE (khong co thoi diem). Tuoi tinh theo `now` luc xem, khong theo luc luu."""
    if observed_at is None:
        return "NONE"
    age = now - observed_at
    return "STALE" if age > timedelta(minutes=params.stale_after_minutes) else "CURRENT"
