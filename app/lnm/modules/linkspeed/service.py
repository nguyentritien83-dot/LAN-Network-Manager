"""Dieu phoi Link Speed (B2b): doc ket qua Discovery (B2, CHI DOC), doc nguon toc do, gan, ghi anh chup bang JSON Store.

Khong sua B2. Thiet bi lay tu ban ghi Discovery moi nhat qua discovery_report.build_report (da kiem tra cau truc).
Loi o bat ky buoc nao truoc khi ghi thi KHONG ghi gi. Lich su hong -> dung, khong ghi de.
"""
from __future__ import annotations

import ipaddress
import logging
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from lnm.core.errors import StorageError
from lnm.core.registry import ModuleSpec
from lnm.modules.discovery.adapters import AdapterPolicy
from lnm.modules.discovery.models import DiscoveryError, parse_aware
from lnm.modules.linkspeed.adapters import SpeedAdapter
from lnm.modules.linkspeed.attribution import attribute
from lnm.modules.linkspeed.models import Group, LinkSpeedError, LinkSpeedParams, SpeedInput
from lnm.modules.reports import discovery_report as DR
from lnm.modules.subnets.subnets import SubnetRegistry

MODULE_SPEC = ModuleSpec(name="linkspeed", network_access=False,
                         description="Toc do lien ket (Link Speed) tu du lieu switch/Agent; khong phai Traffic Usage")


def store_name(subnet_id: str) -> str:
    return "linkspeed_" + subnet_id


def read_snapshots(store: Any, subnet_id: str) -> List[Any]:
    try:
        data = store.read(store_name(subnet_id), default=None)
    except StorageError as e:
        raise LinkSpeedError("khong doc duoc lich su Link Speed: %s" % e)
    if data is None:
        return []
    if not isinstance(data, dict) or not isinstance(data.get("snapshots"), list):
        raise LinkSpeedError("tep lich su Link Speed hong (sai cau truc); dung, khong ghi de")
    return data["snapshots"]


def _last_known(snapshots: List[Any]) -> Dict[str, Dict[str, Any]]:
    """MAC -> toc do gan nhat tung duoc gan (chi de THAM KHAO, khong bao gio tinh la hien tai)."""
    out: Dict[str, Dict[str, Any]] = {}
    for snap in snapshots:
        if not isinstance(snap, dict) or not isinstance(snap.get("devices"), list):
            continue
        for d in snap["devices"]:
            try:
                if (isinstance(d, dict) and isinstance(d.get("mac"), str) and isinstance(d.get("speed_mbps"), int)
                        and not isinstance(d["speed_mbps"], bool) and d["speed_mbps"] > 0):
                    parse_aware(d.get("observed_at"))
                    out[d["mac"]] = {"speed_mbps": d["speed_mbps"], "observed_at": d["observed_at"], "source": d.get("source")}
            except (ValueError, TypeError):
                continue
    return out


class LinkSpeedService:
    def __init__(self, registry: SubnetRegistry, store: Any, adapter: SpeedAdapter, params: Optional[LinkSpeedParams] = None,
                 allow_network: bool = False, network_adapters_allowed: Any = (), logger: Optional[logging.Logger] = None):
        self._registry = registry
        self._store = store
        self._adapter = adapter
        self._params = params or LinkSpeedParams()
        self._policy = AdapterPolicy(allow_network, network_adapters_allowed)
        self._log = logger or logging.getLogger("lnm")

    def run(self, subnet_id: str, now: datetime) -> Dict[str, Any]:
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise LinkSpeedError("thoi diem hien tai phai co mui gio")
        subnet = self._registry.get(subnet_id)
        self._policy.check(self._adapter)
        snaps = read_snapshots(self._store, subnet.subnet_id)
        prev = [parse_aware(s.get("captured_at")) for s in snaps if isinstance(s, dict) and isinstance(s.get("captured_at"), str)]
        if prev and now <= max(prev):
            raise LinkSpeedError("thoi diem anh chup khong lon hon anh chup truoc; khong ghi")
        try:
            rep = DR.build_report(self._store, subnet.subnet_id)
        except DiscoveryError as e:
            raise LinkSpeedError("khong co ket qua Discovery dung duoc: %s" % e)
        try:
            src = self._adapter.read()
        except LinkSpeedError:
            raise
        except Exception as e:
            raise LinkSpeedError("nguon du lieu loi (%s); khong ghi gi" % type(e).__name__)
        if not isinstance(src, SpeedInput):
            raise LinkSpeedError("nguon du lieu tra ve khong hop le")

        p = self._params
        problems = list(src.problems)
        horizon = now + timedelta(minutes=p.clock_skew_minutes)
        net = subnet.network

        def in_scope(scope: Any) -> bool:
            if scope is None:
                return True
            return any(net.overlaps(ipaddress.ip_network(c)) for c in scope)

        switches = []
        unread = 0
        out_of_scope = 0
        for s in src.switches:
            if not in_scope(s.scope_cidrs):
                out_of_scope += 1
            elif s.observed_at > horizon:
                problems.append("switch %s bi loai: thoi diem doc o tuong lai" % s.switch_id)
                unread += 1
            else:
                switches.append(s)
        for sc in src.invalid_switches:
            if in_scope(sc):
                unread += 1
            else:
                out_of_scope += 1
        agents = []
        for a in src.agents:
            if a.observed_at > horizon:
                problems.append("agent %s bi loai: thoi diem doc o tuong lai" % a.mac)
            else:
                agents.append(a)

        cand = [r for r in rep["rows"] if r["status"] in ("ACTIVE", "LIKELY_IN_USE")]
        mac_count: Dict[str, int] = {}
        for r in cand:
            if len(r["macs"]) == 1:
                mac_count[r["macs"][0]] = mac_count.get(r["macs"][0], 0) + 1
        known = _last_known(snaps)
        devices: List[Dict[str, Any]] = []
        for r in cand:
            d = attribute(r["ip"], r["macs"], r["hostnames"], switches, agents, src.intermediate_macs, p, unread)
            if d["mac"] and mac_count.get(d["mac"], 0) > 1:
                d["flags"].append("MAC_SHARED_BY_MULTIPLE_IPS")
            if d["speed_mbps"] is None and d["mac"] in known:
                d["last_known"] = known[d["mac"]]
            d["flags"] = sorted(set(d["flags"]))
            devices.append(d)

        by_group = {g.value: 0 for g in Group}
        for d in devices:
            by_group[d["group"]] += 1
        snap_id = "ls-%s-%s" % (subnet.subnet_id, now.strftime("%Y%m%dT%H%M%S%z"))
        record = {
            "snapshot_id": snap_id, "subnet_id": subnet.subnet_id, "cidr": subnet.cidr, "captured_at": now.isoformat(),
            "discovery_scan_id": rep["scan_id"], "collector": src.adapter_name, "collector_requires_network": bool(src.requires_network),
            "params_used": p.to_dict(), "source_problems": problems,
            "switch_scope": {"in_scope_valid": len(switches), "in_scope_unread": unread + sum(1 for s in switches if not s.mac_table_ok),
                             "out_of_scope_ignored": out_of_scope},
            "summary": {"total": len(devices), "by_group": by_group}, "devices": devices,
        }
        keep = (list(snaps) + [record])[-p.history_keep:]
        self._store.write(store_name(subnet.subnet_id), {"subnet_id": subnet.subnet_id, "snapshots": keep})
        self._log.info("LinkSpeed %s: %s", subnet.cidr, ", ".join("%s=%d" % kv for kv in by_group.items()))
        return record
