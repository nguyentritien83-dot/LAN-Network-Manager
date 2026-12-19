"""Quan ly subnet (B2): chinh sach IPv4, kiem tra CIDR, danh sach IP quet, kho subnet bang JSON.

Chinh sach (chi IPv4):
 - Chi nhan dang a.b.c.d/n; tu choi netmask dai, thieu prefix, so 0 dung dau, bit may chu khac 0, /31 va /32, IPv6.
 - Subnet phai nam tron trong mot trong ba khoi rieng RFC 1918 (danh sach cho phep ro rang).
 - Tu choi: cong cong, loopback, link-local, multicast, reserved, CGNAT, 0.0.0.0/8.
 - Khong chong lan, khong trung CIDR (CIDR la dinh danh), khong trung ten (khong phan biet hoa thuong).
 - IP loai tru phai nam trong dai host cua subnet; sai thi tu choi ca thao tac.
 - Gioi han: so IP host THUC TE dua vao danh sach quet (host kha dung tru IP loai tru) <= max_hosts.
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from lnm.core.errors import LnmError, StorageError

_PRIVATE_BLOCKS = (
    ipaddress.IPv4Network("10.0.0.0/8"),
    ipaddress.IPv4Network("172.16.0.0/12"),
    ipaddress.IPv4Network("192.168.0.0/16"),
)
_CGNAT = ipaddress.IPv4Network("100.64.0.0/10")
_CIDR = re.compile(r"(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})/(\d{1,2})")
_IPV4 = re.compile(r"(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})")
DEFAULT_MAX_HOSTS = 1024


class SubnetPolicyError(LnmError):
    """Subnet hoac danh sach loai tru vi pham chinh sach."""


def strict_ipv4(text: Any) -> ipaddress.IPv4Address:
    """Chi nhan IPv4 dang a.b.c.d (khong so 0 dung dau, khong khoang trang)."""
    if not isinstance(text, str):
        raise ValueError("IPv4 phai la chuoi")
    m = _IPV4.fullmatch(text)
    if not m:
        raise ValueError("khong phai IPv4 dang a.b.c.d")
    for part in m.groups():
        if str(int(part)) != part or int(part) > 255:
            raise ValueError("octet khong hop le")
    return ipaddress.IPv4Address(text)


def _reject_reason(net: ipaddress.IPv4Network) -> str:
    a = net.network_address
    if a.is_loopback:
        return "dai loopback khong duoc phep"
    if a.is_link_local:
        return "dai link-local khong duoc phep"
    if a.is_multicast:
        return "dai multicast khong duoc phep"
    if str(a).startswith("0."):
        return "dai 0.0.0.0/8 khong duoc phep"
    if a.is_reserved:
        return "dai reserved khong duoc phep"
    if a in _CGNAT:
        return "dai CGNAT (100.64.0.0/10) khong duoc phep"
    if a.is_global:
        return "dai cong cong khong duoc phep"
    return "subnet phai nam tron trong mot khoi rieng RFC 1918 (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16)"


def parse_cidr(text: Any) -> ipaddress.IPv4Network:
    if not isinstance(text, str) or not text.strip():
        raise SubnetPolicyError("CIDR phai la chuoi khong rong")
    s = text.strip()
    if ":" in s:
        raise SubnetPolicyError("B2 chi ho tro IPv4")
    m = _CIDR.fullmatch(s)
    if not m:
        raise SubnetPolicyError("CIDR phai co dang a.b.c.d/n (khong dung netmask, khong thieu prefix)")
    try:
        strict_ipv4(s.split("/")[0])
    except ValueError:
        raise SubnetPolicyError("dia chi IPv4 khong hop le")
    p = m.group(5)
    if str(int(p)) != p:
        raise SubnetPolicyError("prefix khong hop le")
    if int(p) > 30:
        raise SubnetPolicyError("prefix /31 va /32 khong duoc ho tro")
    try:
        net = ipaddress.IPv4Network(s, strict=True)
    except ValueError:
        fixed = ipaddress.IPv4Network(s, strict=False)
        raise SubnetPolicyError("CIDR co bit may chu khac 0 (dang dung la %s)" % fixed)
    if not any(net.subnet_of(b) for b in _PRIVATE_BLOCKS):
        raise SubnetPolicyError(_reject_reason(net))
    return net


def subnet_id_for(net: ipaddress.IPv4Network) -> str:
    return str(net).replace(".", "_").replace("/", "_")


def parse_exclusions(net: ipaddress.IPv4Network, items: Any) -> Tuple[str, ...]:
    """Kiem tra IP loai tru: phai la IPv4 hop le nam trong dai host. Sai thi tu choi ca thao tac."""
    if items is None:
        return ()
    if isinstance(items, (str, bytes)) or not isinstance(items, (list, tuple, set, frozenset)):
        raise SubnetPolicyError("danh sach loai tru phai la danh sach IP")
    bad: List[str] = []
    good = set()
    for it in items:
        try:
            ip = strict_ipv4(it)
        except ValueError:
            bad.append(repr(it)[:40])
            continue
        if not (net.network_address < ip < net.broadcast_address):
            bad.append(str(ip))
        else:
            good.add(ip)
    if bad:
        raise SubnetPolicyError("IP loai tru khong hop le hoac nam ngoai dai host cua %s: %s" % (net, ", ".join(bad)))
    return tuple(str(i) for i in sorted(good))


def effective_host_count(net: ipaddress.IPv4Network, exclusions: Iterable[str]) -> int:
    """So IP host thuc te dua vao danh sach quet; tinh bang so hoc, khong liet ke dai lon."""
    return (net.num_addresses - 2) - len(tuple(exclusions))


def check_host_limit(net: ipaddress.IPv4Network, exclusions: Iterable[str], max_hosts: int) -> int:
    n = effective_host_count(net, exclusions)
    if n > max_hosts:
        raise SubnetPolicyError("so IP host thuc te dua vao danh sach quet la %d, vuot gioi han %d" % (n, max_hosts))
    return n


def host_ips(net: ipaddress.IPv4Network, exclusions: Iterable[str] = (), max_hosts: int = DEFAULT_MAX_HOSTS) -> List[str]:
    excl = tuple(exclusions)
    check_host_limit(net, excl, max_hosts)
    ex = set(excl)
    return [str(h) for h in net.hosts() if str(h) not in ex]


def _clean_name(name: Any) -> str:
    if not isinstance(name, str):
        raise SubnetPolicyError("ten subnet phai la chuoi")
    n = name.strip()
    if not (1 <= len(n) <= 64):
        raise SubnetPolicyError("ten subnet phai dai 1-64 ky tu")
    if any(ord(c) < 32 or ord(c) == 127 for c in n):
        raise SubnetPolicyError("ten subnet khong duoc chua ky tu dieu khien")
    return n


@dataclass(frozen=True)
class Subnet:
    subnet_id: str
    cidr: str
    name: str
    exclusions: Tuple[str, ...]
    created_at: str

    @property
    def network(self) -> ipaddress.IPv4Network:
        return ipaddress.IPv4Network(self.cidr)

    def to_dict(self) -> Dict[str, Any]:
        return {"subnet_id": self.subnet_id, "cidr": self.cidr, "name": self.name,
                "exclusions": list(self.exclusions), "created_at": self.created_at}

    @classmethod
    def from_dict(cls, d: Any) -> "Subnet":
        if not isinstance(d, dict) or set(d) != {"subnet_id", "cidr", "name", "exclusions", "created_at"}:
            raise SubnetPolicyError("ban ghi subnet hong (sai cau truc)")
        net = parse_cidr(d["cidr"])
        if str(net) != d["cidr"] or d["subnet_id"] != subnet_id_for(net):
            raise SubnetPolicyError("ban ghi subnet hong (cidr/subnet_id khong khop)")
        if not isinstance(d["created_at"], str):
            raise SubnetPolicyError("ban ghi subnet hong (created_at)")
        return cls(d["subnet_id"], str(net), _clean_name(d["name"]), parse_exclusions(net, d["exclusions"]), d["created_at"])


class SubnetRegistry:
    STORE_NAME = "subnets"

    def __init__(self, store: Any, max_hosts: int = DEFAULT_MAX_HOSTS, clock: Optional[Callable[[], datetime]] = None):
        if isinstance(max_hosts, bool) or not isinstance(max_hosts, int) or max_hosts < 1:
            raise SubnetPolicyError("max_hosts phai la so nguyen >= 1")
        self._store = store
        self.max_hosts = max_hosts
        self._clock = clock or (lambda: datetime.now().astimezone())

    def list(self) -> List[Subnet]:
        try:
            data = self._store.read(self.STORE_NAME, default=[])
        except StorageError as e:
            raise SubnetPolicyError("khong doc duoc kho subnet: %s" % e)
        if not isinstance(data, list):
            raise SubnetPolicyError("kho subnet hong (khong phai danh sach)")
        return [Subnet.from_dict(d) for d in data]

    def get(self, subnet_id: str) -> Subnet:
        for s in self.list():
            if s.subnet_id == subnet_id:
                return s
        raise SubnetPolicyError("khong co subnet '%s'" % subnet_id)

    def _save(self, items: List[Subnet]) -> None:
        self._store.write(self.STORE_NAME, [s.to_dict() for s in items])

    def add(self, cidr: Any, name: Any, exclusions: Any = ()) -> Subnet:
        net = parse_cidr(cidr)
        nm = _clean_name(name)
        excl = parse_exclusions(net, exclusions)
        check_host_limit(net, excl, self.max_hosts)
        sid = subnet_id_for(net)
        items = self.list()
        for s in items:
            if s.subnet_id == sid:
                raise SubnetPolicyError("CIDR %s da ton tai (ten hien tai: %s)" % (net, s.name))
            if net.overlaps(s.network):
                raise SubnetPolicyError("%s chong lan voi subnet da co %s" % (net, s.cidr))
            if s.name.casefold() == nm.casefold():
                raise SubnetPolicyError("ten '%s' da duoc dung cho subnet %s" % (nm, s.cidr))
        new = Subnet(sid, str(net), nm, excl, self._clock().isoformat())
        self._save(items + [new])
        return new

    def set_exclusions(self, subnet_id: str, exclusions: Any) -> Subnet:
        items = self.list()
        for i, s in enumerate(items):
            if s.subnet_id == subnet_id:
                excl = parse_exclusions(s.network, exclusions)
                check_host_limit(s.network, excl, self.max_hosts)
                items[i] = Subnet(s.subnet_id, s.cidr, s.name, excl, s.created_at)
                self._save(items)
                return items[i]
        raise SubnetPolicyError("khong co subnet '%s'" % subnet_id)

    def rename(self, subnet_id: str, name: Any) -> Subnet:
        nm = _clean_name(name)
        items = self.list()
        for s in items:
            if s.subnet_id != subnet_id and s.name.casefold() == nm.casefold():
                raise SubnetPolicyError("ten '%s' da duoc dung cho subnet %s" % (nm, s.cidr))
        for i, s in enumerate(items):
            if s.subnet_id == subnet_id:
                items[i] = Subnet(s.subnet_id, s.cidr, nm, s.exclusions, s.created_at)
                self._save(items)
                return items[i]
        raise SubnetPolicyError("khong co subnet '%s'" % subnet_id)

    def remove(self, subnet_id: str) -> None:
        items = self.list()
        rest = [s for s in items if s.subnet_id != subnet_id]
        if len(rest) == len(items):
            raise SubnetPolicyError("khong co subnet '%s'" % subnet_id)
        self._save(rest)

    def scan_ips(self, subnet_id: str) -> List[str]:
        s = self.get(subnet_id)
        return host_ips(s.network, s.exclusions, self.max_hosts)
