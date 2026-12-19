"""Kieu du lieu cua Network Discovery (B2): trang thai, quan sat, tham so.

Nguyen tac: "POSSIBLY_FREE" la KHA NANG chua su dung, khong phai xac nhan IP trong. Khong co trang thai "trong chac chan".
"""
from __future__ import annotations

import enum
import re
from dataclasses import dataclass, field, fields
from datetime import datetime
from typing import Any, Dict, List, Optional

from lnm.core.errors import LnmError
from lnm.core.logging_setup import is_sensitive_key


class DiscoveryError(LnmError):
    """Loi chung cua Discovery."""


class AdapterBlocked(DiscoveryError):
    """Adapter khong duoc phep chay (thieu khai bao hoac bi chan quyen mang)."""


class HistoryUnreadable(DiscoveryError):
    """Tep lich su khong doc duoc hoac hong; dung quet va khong ghi gi de tranh mat lich su."""


class IpStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    LIKELY_IN_USE = "LIKELY_IN_USE"
    POSSIBLY_FREE = "POSSIBLY_FREE"
    UNKNOWN = "UNKNOWN"
    EXCLUDED = "EXCLUDED"


class Confidence(str, enum.Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NONE = "NONE"


class IcmpState(str, enum.Enum):
    REPLY = "REPLY"
    NO_REPLY = "NO_REPLY"
    ERROR = "ERROR"
    NOT_ATTEMPTED = "NOT_ATTEMPTED"


class ArpState(str, enum.Enum):
    ACTIVE_REPLY = "ACTIVE_REPLY"   # phan hoi moi thu duoc trong lan quet nay (bang chung manh)
    CACHE_ONLY = "CACHE_ONLY"       # ban ghi co san, khong chung minh thiet bi vua phan hoi (bang chung yeu)
    NO_ENTRY = "NO_ENTRY"           # da thu, khong co phan hoi (xac dinh)
    ERROR = "ERROR"
    NOT_ATTEMPTED = "NOT_ATTEMPTED"


# kind -> do manh. Chi bang chung THUC TE cua lan quet moi duoc ghi vao ban ghi; "tung thay" khong duoc ghi thanh bang chung.
EVIDENCE_STRENGTH = {"icmp": "strong", "arp_active": "strong", "arp_cache": "weak", "hostname": "weak"}

_MAC_FORMS = (
    re.compile(r"[0-9a-f]{2}([:-])[0-9a-f]{2}(?:\1[0-9a-f]{2}){4}", re.I),
    re.compile(r"[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}", re.I),
    re.compile(r"[0-9a-f]{12}", re.I),
)


def normalize_mac(text: Any) -> Optional[str]:
    """Chuan hoa MAC ve aa:bb:cc:dd:ee:ff; tra None neu sai dinh dang, toan 0, broadcast hoac multicast."""
    if not isinstance(text, str):
        return None
    s = text.strip()
    if not any(f.fullmatch(s) for f in _MAC_FORMS):
        return None
    hexs = re.sub(r"[^0-9a-f]", "", s.lower())
    if hexs in ("0" * 12, "f" * 12) or int(hexs[:2], 16) & 1:
        return None
    return ":".join(hexs[i:i + 2] for i in range(0, 12, 2))


def parse_aware(value: Any) -> datetime:
    """Doc thoi gian ISO bat buoc co mui gio; sai thi ValueError."""
    if not isinstance(value, str):
        raise ValueError("thoi gian phai la chuoi")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("thoi gian phai co mui gio")
    return dt


@dataclass(frozen=True)
class DiscoveryParams:
    """Tham so mac dinh da duyet; cau hinh duoc, khong dat cung trong logic."""
    min_free_scans: int = 5
    min_free_days: int = 3
    recent_window_scans: int = 5
    history_keep: int = 30
    max_hosts_per_subnet: int = 1024
    max_probes_per_second: int = 10

    def __post_init__(self) -> None:
        for f in fields(self):
            v = getattr(self, f.name)
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise DiscoveryError("tham so %s phai la so nguyen duong" % f.name)
        if self.history_keep < max(self.min_free_scans, self.recent_window_scans):
            raise DiscoveryError("history_keep phai >= min_free_scans va recent_window_scans")

    @classmethod
    def from_dict(cls, d: Any) -> "DiscoveryParams":
        if not isinstance(d, dict):
            raise DiscoveryError("tham so phai la doi tuong")
        allowed = {f.name for f in fields(cls)}
        for k in d:
            if is_sensitive_key(k):
                raise DiscoveryError("tham so khong duoc chua truong nhay cam: %s" % k)
            if k not in allowed:
                raise DiscoveryError("tham so khong ho tro: %s" % k)
        return cls(**d)

    def to_dict(self) -> Dict[str, int]:
        return {f.name: getattr(self, f.name) for f in fields(self)}


@dataclass(frozen=True)
class Observation:
    ip: str
    icmp: IcmpState
    arp: ArpState
    mac: Optional[str] = None
    hostname: Optional[str] = None
    rtt_ms: Optional[float] = None
    arp_unspecified: bool = False   # adapter khong ghi ro nguon ARP -> xu ly nhu bo dem


@dataclass
class ScanInput:
    cidr: str
    started_at: datetime
    finished_at: datetime
    adapter_name: str
    requires_network: bool
    arp_available: bool
    complete: bool
    observations: List[Observation] = field(default_factory=list)
