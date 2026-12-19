"""Dieu phoi mot lan quet Discovery (B2) va ghi lich su bang JSON Store cua B1.

Luong: kiem tra adapter -> doc lich su (hong thi DUNG, khong ghi) -> sinh danh sach IP -> adapter.scan
 -> kiem tra du lieu (IP ngoai subnet bi bo, quan sat trung giu moi MAC, IP thieu = NOT_ATTEMPTED va lan quet khong day du)
 -> phan loai -> ghi ban ghi moi (cat con history_keep). Loi o bat ky buoc nao truoc khi ghi thi KHONG ghi gi.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from lnm.core.errors import StorageError
from lnm.core.registry import ModuleSpec
from lnm.modules.discovery import history as H
from lnm.modules.discovery.adapters import AdapterPolicy, ProbeAdapter
from lnm.modules.discovery.classifier import classify_ip, excluded_result, merge, probe_ok
from lnm.modules.discovery.models import (ArpState, DiscoveryError, DiscoveryParams, HistoryUnreadable, IcmpState,
                                          IpStatus, Observation, ScanInput)
from lnm.modules.subnets.subnets import SubnetRegistry, strict_ipv4

# Module Discovery chi dieu phoi va doc du lieu; quyen mang duoc kiem soat THEO TUNG ADAPTER (AdapterPolicy).
MODULE_SPEC = ModuleSpec(name="discovery", network_access=False,
                         description="Phat hien IP: dieu phoi quet, phan loai, lich su (quyen mang theo adapter)")


def history_store_name(subnet_id: str) -> str:
    return "scans_" + subnet_id


class DiscoveryScanner:
    def __init__(self, registry: SubnetRegistry, store: Any, adapter: ProbeAdapter, params: Optional[DiscoveryParams] = None,
                 allow_network: bool = False, network_adapters_allowed: Any = (),
                 logger: Optional[logging.Logger] = None):
        self._registry = registry
        self._store = store
        self._adapter = adapter
        self._params = params or DiscoveryParams()
        self._policy = AdapterPolicy(allow_network, network_adapters_allowed)
        self._log = logger or logging.getLogger("lnm")

    def _read_history(self, subnet_id: str, cidr: str) -> List[Any]:
        try:
            data = self._store.read(history_store_name(subnet_id), default=None)
        except StorageError as e:
            raise HistoryUnreadable("khong doc duoc lich su quet: %s" % e)
        if data is None:
            return []
        if not isinstance(data, dict) or not isinstance(data.get("scans"), list):
            raise HistoryUnreadable("tep lich su hong (sai cau truc); dung quet, khong ghi de")
        return data["scans"]

    def run_scan(self, subnet_id: str) -> Dict[str, Any]:
        subnet = self._registry.get(subnet_id)
        self._policy.check(self._adapter)
        records = self._read_history(subnet.subnet_id, subnet.cidr)
        views = H.annotate_history(records, subnet.cidr)

        scan_ips = self._registry.scan_ips(subnet.subnet_id)
        p = self._params
        if len(scan_ips) > p.max_hosts_per_subnet:
            raise DiscoveryError("so IP quet %d vuot max_hosts_per_subnet=%d" % (len(scan_ips), p.max_hosts_per_subnet))
        try:
            si = self._adapter.scan(subnet, tuple(scan_ips), p)
        except DiscoveryError:
            raise
        except Exception as e:
            raise DiscoveryError("adapter loi (%s); khong ghi gi vao lich su" % type(e).__name__)
        if not isinstance(si, ScanInput) or si.cidr != subnet.cidr:
            raise DiscoveryError("adapter tra ve du lieu khong hop le")
        if (not isinstance(si.started_at, datetime) or si.started_at.tzinfo is None or si.started_at.utcoffset() is None
                or not isinstance(si.finished_at, datetime) or si.finished_at.tzinfo is None or si.finished_at < si.started_at):
            raise DiscoveryError("thoi gian lan quet khong hop le (can mui gio, finished >= started)")
        last_ok = [v.started for v in views if v.ok]
        if last_ok and si.started_at <= last_ok[-1]:
            raise DiscoveryError("thoi gian lan quet khong lon hon lan quet truoc; khong ghi")
        if not isinstance(si.complete, bool) or not isinstance(si.arp_available, bool):
            raise DiscoveryError("complete/arp_available phai la true/false")

        net = subnet.network
        in_list = set(scan_ips)
        excluded = set(subnet.exclusions)
        groups: Dict[str, List[Observation]] = {}
        ignored_out = ignored_excl = ignored_bad = obs_in = 0
        for o in si.observations:
            try:
                ip = str(strict_ipv4(o.ip))
            except ValueError:
                ignored_bad += 1
                continue
            if ip in excluded:
                ignored_excl += 1
            elif ip not in in_list:
                ignored_out += 1
            else:
                groups.setdefault(ip, []).append(o)
                obs_in += 1
        missing = [ip for ip in scan_ips if ip not in groups]
        for ip in missing:
            groups[ip] = [Observation(ip=ip, icmp=IcmpState.NOT_ATTEMPTED, arp=ArpState.NOT_ATTEMPTED)]
        complete = si.complete and not missing

        results: List[Dict[str, Any]] = []
        errors = 0
        for ip in scan_ips:
            m = merge(groups[ip])
            r = classify_ip(ip, m, complete, si.arp_available, si.started_at, views, p)
            if not r["probe_ok"]:
                errors += 1
            results.append(r)
        for ip in subnet.exclusions:
            results.append(excluded_result(ip))
        results.sort(key=lambda r: tuple(int(x) for x in r["ip"].split(".")))

        summary = {s.value: 0 for s in IpStatus}
        for r in results:
            summary[r["status"]] += 1
        scan_id = "%s-%s" % (subnet.subnet_id, si.started_at.strftime("%Y%m%dT%H%M%S%z"))
        existing = {r.get("scan_id") for r in records if isinstance(r, dict)}
        n = 1
        base = scan_id
        while scan_id in existing:
            n += 1
            scan_id = "%s-%d" % (base, n)
        record = {
            "scan_id": scan_id, "cidr": subnet.cidr, "started_at": si.started_at.isoformat(),
            "finished_at": si.finished_at.isoformat(), "adapter": si.adapter_name,
            "adapter_requires_network": bool(si.requires_network), "complete": complete,
            "arp_available": si.arp_available, "params_used": p.to_dict(),
            "stats": {"ip_count": len(scan_ips), "probe_error_count": errors, "missing_observations": len(missing),
                      "ignored_out_of_subnet": ignored_out, "ignored_excluded": ignored_excl,
                      "ignored_invalid_ip": ignored_bad, "duplicate_observations": obs_in - (len(scan_ips) - len(missing))},
            "summary": summary, "results": results,
        }
        keep = (list(records) + [record])[-p.history_keep:]
        self._store.write(history_store_name(subnet.subnet_id), {"subnet_id": subnet.subnet_id, "cidr": subnet.cidr, "scans": keep})
        self._log.info("Discovery %s: %s", subnet.cidr, ", ".join("%s=%d" % kv for kv in summary.items()))
        return record

    def latest(self, subnet_id: str) -> Optional[Dict[str, Any]]:
        subnet = self._registry.get(subnet_id)
        recs = self._read_history(subnet.subnet_id, subnet.cidr)
        return recs[-1] if recs else None
