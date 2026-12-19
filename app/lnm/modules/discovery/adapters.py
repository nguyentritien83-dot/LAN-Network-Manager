"""Adapter thu thap quan sat cho Discovery (B2).

B2 CHI co giao dien ProbeAdapter va FixtureAdapter (doc du lieu mau). KHONG co adapter cham mang that.
Moi adapter BAT BUOC khai bao `name` va `requires_network` (true/false), khong co mac dinh.
Adapter mang that trong tuong lai phai khai bao requires_network=True, la module rieng, va chi chay khi
allow_network=true VA adapter nam trong danh sach cho phep (hai khoa).

Hop dong adapter mang that (chua viet): ton trong params.max_probes_per_second; tra ve ScanInput co mui gio;
danh dau ro ARP chu dong hay bo dem; bao complete=false neu chua quet het.
"""
from __future__ import annotations

import abc
import json
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence

from lnm.modules.discovery.models import (AdapterBlocked, ArpState, DiscoveryError, DiscoveryParams, IcmpState,
                                          Observation, ScanInput, parse_aware)


class ProbeAdapter(abc.ABC):
    """Giao dien. Lop con phai co thuoc tinh lop `name` (str) va `requires_network` (bool)."""

    @abc.abstractmethod
    def scan(self, subnet: Any, ips: Sequence[str], params: DiscoveryParams) -> ScanInput:
        raise NotImplementedError


class AdapterPolicy:
    def __init__(self, allow_network: bool = False, network_adapters_allowed: Iterable[str] = ()):
        if not isinstance(allow_network, bool):
            raise AdapterBlocked("allow_network phai la true/false")
        self.allow_network = allow_network
        self.network_adapters_allowed = frozenset(network_adapters_allowed)

    def check(self, adapter: Any) -> None:
        name = getattr(adapter, "name", None)
        rn = getattr(adapter, "requires_network", None)
        if not isinstance(name, str) or not name.strip():
            raise AdapterBlocked("adapter khong khai bao ten")
        if not isinstance(rn, bool):
            raise AdapterBlocked("adapter '%s' khong khai bao requires_network (true/false)" % name)
        if rn:
            if not self.allow_network:
                raise AdapterBlocked("adapter '%s' can mang nhung allow_network=false" % name)
            if name not in self.network_adapters_allowed:
                raise AdapterBlocked("adapter '%s' can mang nhung chua duoc cho phep ro rang" % name)


_ICMP = {s.value: s for s in IcmpState}
_ARP = {"ACTIVE": ArpState.ACTIVE_REPLY, "CACHE": ArpState.CACHE_ONLY, "NONE": ArpState.NO_ENTRY,
        "ERROR": ArpState.ERROR, "NOT_ATTEMPTED": ArpState.NOT_ATTEMPTED, "UNSPECIFIED": ArpState.CACHE_ONLY}
_OBS_KEYS = {"ip", "icmp", "arp", "mac", "hostname", "rtt_ms"}
_SCAN_KEYS = {"started_at", "finished_at", "complete", "arp_available", "default", "observations", "omit"}


def _obs(d: Dict[str, Any], where: str) -> Observation:
    if not isinstance(d, dict) or set(d) - _OBS_KEYS or "ip" not in d or "icmp" not in d or "arp" not in d:
        raise DiscoveryError("du lieu mau sai cau truc quan sat (%s)" % where)
    if d["icmp"] not in _ICMP or d["arp"] not in _ARP:
        raise DiscoveryError("du lieu mau co gia tri icmp/arp khong hop le (%s)" % where)
    rtt = d.get("rtt_ms")
    if rtt is not None and (isinstance(rtt, bool) or not isinstance(rtt, (int, float))):
        raise DiscoveryError("rtt_ms khong hop le (%s)" % where)
    return Observation(ip=d["ip"], icmp=_ICMP[d["icmp"]], arp=_ARP[d["arp"]], mac=d.get("mac"),
                       hostname=d.get("hostname"), rtt_ms=rtt, arp_unspecified=(d["arp"] == "UNSPECIFIED"))


class FixtureAdapter(ProbeAdapter):
    """Phat lai cac lan quet da kich ban tu du lieu mau. KHONG mo ket noi, KHONG gui goi, chi doc tep luc khoi tao."""

    name = "fixture"
    requires_network = False

    def __init__(self, scans_by_cidr: Dict[str, List[Dict[str, Any]]]):
        if not isinstance(scans_by_cidr, dict):
            raise DiscoveryError("du lieu mau phai la {cidr: [lan_quet,...]}")
        self._scripts: Dict[str, List[Dict[str, Any]]] = {}
        self._cursor: Dict[str, int] = {}
        self.calls: List[Dict[str, Any]] = []
        for cidr, scans in scans_by_cidr.items():
            if not isinstance(scans, list):
                raise DiscoveryError("danh sach lan quet cua %s phai la list" % cidr)
            for i, s in enumerate(scans):
                self._validate_script(s, "%s[%d]" % (cidr, i))
            self._scripts[cidr] = scans

    @classmethod
    def from_file(cls, path: str) -> "FixtureAdapter":
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if not isinstance(data, dict) or "cidr" not in data or "scans" not in data or set(data) - {"cidr", "scans", "note"}:
            raise DiscoveryError("tep du lieu mau phai co dang {\"cidr\":..., \"scans\":[...]}")
        return cls({data["cidr"]: data["scans"]})

    @staticmethod
    def _validate_script(s: Any, where: str) -> None:
        if not isinstance(s, dict) or set(s) - _SCAN_KEYS or not {"started_at", "finished_at", "complete", "arp_available"} <= set(s):
            raise DiscoveryError("lan quet mau sai cau truc (%s)" % where)
        if not isinstance(s["complete"], bool) or not isinstance(s["arp_available"], bool):
            raise DiscoveryError("complete/arp_available phai la true/false (%s)" % where)
        try:
            a, b = parse_aware(s["started_at"]), parse_aware(s["finished_at"])
        except (ValueError, TypeError):
            raise DiscoveryError("thoi gian lan quet mau khong hop le (%s)" % where)
        if b < a:
            raise DiscoveryError("finished_at som hon started_at (%s)" % where)
        for o in s.get("observations", []):
            _obs(o, where)
        if "default" in s:
            _obs(dict(s["default"], ip="0.0.0.0"), where)
        if not isinstance(s.get("omit", []), list):
            raise DiscoveryError("omit phai la danh sach (%s)" % where)

    def scan(self, subnet: Any, ips: Sequence[str], params: DiscoveryParams) -> ScanInput:
        cidr = subnet.cidr
        self.calls.append({"cidr": cidr, "ip_count": len(ips), "params": params.to_dict()})
        scripts = self._scripts.get(cidr)
        if not scripts:
            raise DiscoveryError("khong co du lieu mau cho %s" % cidr)
        i = self._cursor.get(cidr, 0)
        if i >= len(scripts):
            raise DiscoveryError("het du lieu mau cho %s" % cidr)
        self._cursor[cidr] = i + 1
        s = scripts[i]
        where = "%s[%d]" % (cidr, i)
        explicit = [_obs(o, where) for o in s.get("observations", [])]
        listed = {o.ip for o in explicit}
        omit = set(s.get("omit", []))
        obs = list(explicit)
        if "default" in s:
            for ip in ips:
                if ip not in listed and ip not in omit:
                    obs.append(_obs(dict(s["default"], ip=ip), where))
        return ScanInput(cidr=cidr, started_at=parse_aware(s["started_at"]), finished_at=parse_aware(s["finished_at"]),
                         adapter_name=self.name, requires_network=self.requires_network,
                         arp_available=s["arp_available"], complete=s["complete"], observations=obs)
