"""Dieu phoi Topology (B3): doc nguon (fixture), doc Discovery (B2) va Link Speed (B2b) CHI DOC, dung do thi, ghi anh chup JSON.

Khong sua du lieu B2/B2b. Discovery/Link Speed la tuy chon (thieu -> khong lam giau, ghi nhan trong anh chup). Loi truoc khi ghi -> khong ghi.
Khoa luu tru theo subnet_id (topology_<subnet_id>) de dung chung co che cua B2/B2b.
"""
from __future__ import annotations

import ipaddress
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from lnm.core.errors import StorageError
from lnm.core.registry import ModuleSpec
from lnm.modules.discovery.adapters import AdapterPolicy
from lnm.modules.discovery.models import DiscoveryError, parse_aware
from lnm.modules.linkspeed.models import LinkSpeedError
from lnm.modules.reports import discovery_report as DR
from lnm.modules.reports import linkspeed_report as LR
from lnm.modules.subnets.subnets import SubnetRegistry
from lnm.modules.topology.adapters import TopologyAdapter
from lnm.modules.topology.builder import build_topology
from lnm.modules.topology.models import TopologyError, TopologyInput, TopologyParams

MODULE_SPEC = ModuleSpec(name="topology", network_access=False,
                         description="Topology: do thi switch/cong/lien ket tu du lieu mau (LLDP, bang MAC); khong phat hien loop")


def store_name(subnet_id: str) -> str:
    return "topology_" + subnet_id


def read_snapshots(store: Any, subnet_id: str) -> List[Any]:
    try:
        data = store.read(store_name(subnet_id), default=None)
    except StorageError as e:
        raise TopologyError("khong doc duoc lich su Topology: %s" % e)
    if data is None:
        return []
    if not isinstance(data, dict) or not isinstance(data.get("snapshots"), list):
        raise TopologyError("tep lich su Topology hong (sai cau truc); dung, khong ghi de")
    return data["snapshots"]


class TopologyService:
    def __init__(self, registry: SubnetRegistry, store: Any, adapter: TopologyAdapter, params: Optional[TopologyParams] = None,
                 allow_network: bool = False, network_adapters_allowed: Any = (), logger: Optional[logging.Logger] = None):
        self._registry = registry
        self._store = store
        self._adapter = adapter
        self._params = params or TopologyParams()
        self._policy = AdapterPolicy(allow_network, network_adapters_allowed)
        self._log = logger or logging.getLogger("lnm")

    def run(self, subnet_id: str, now: datetime) -> Dict[str, Any]:
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise TopologyError("thoi diem hien tai phai co mui gio")
        subnet = self._registry.get(subnet_id)
        self._policy.check(self._adapter)
        snaps = read_snapshots(self._store, subnet.subnet_id)
        prev = []
        for s in snaps:
            if isinstance(s, dict) and isinstance(s.get("captured_at"), str):
                try:
                    prev.append(parse_aware(s["captured_at"]))
                except (ValueError, TypeError):
                    pass
        if prev and now <= max(prev):
            raise TopologyError("thoi diem anh chup khong lon hon anh chup truoc; khong ghi")
        try:
            src = self._adapter.read()
        except TopologyError:
            raise
        except Exception as e:
            raise TopologyError("nguon du lieu loi (%s); khong ghi gi" % type(e).__name__)
        if not isinstance(src, TopologyInput):
            raise TopologyError("nguon du lieu tra ve khong hop le")
        p = self._params
        problems = list(src.problems)
        horizon = now + timedelta(minutes=p.clock_skew_minutes)
        future = [s.switch_id for s in src.switches if s.observed_at > horizon]
        if future:
            src.switches = [s for s in src.switches if s.observed_at <= horizon]
            src.dropped_switch_ids = list(src.dropped_switch_ids) + future
            src.roles = [r for r in src.roles if r.switch_id not in future]
            src.groups = [g for g in src.groups if g.switch_id not in future]
            src.segments = [g for g in src.segments if g.switch_id not in future]
            problems += ["switch %s bi loai: thoi diem doc o tuong lai" % x for x in future]

        disc_rows: List[Dict[str, Any]] = []
        disc_id: Optional[str] = None
        try:
            rep = DR.build_report(self._store, subnet.subnet_id)
            disc_rows, disc_id = rep["rows"], rep["scan_id"]
        except (DiscoveryError, StorageError):
            pass
        ls_rows: List[Dict[str, Any]] = []
        ls_id: Optional[str] = None
        try:
            lrep = LR.build_report(self._store, subnet.subnet_id, now)
            ls_rows, ls_id = lrep["rows"], lrep["snapshot_id"]
        except (LinkSpeedError, StorageError):
            pass

        body = build_topology(src, disc_rows, ls_rows)
        counts = {"nodes": len(body["nodes"]), "links": len(body["links"]), "ports": len(body["ports"]),
                  "endpoints": len(body["endpoints"]), "conflicts": len(body["conflicts"]), "data_gaps": len(body["data_gaps"])}
        record = {"snapshot_id": "tp-%s-%s" % (subnet.subnet_id, now.strftime("%Y%m%dT%H%M%S%z")), "subnet_id": subnet.subnet_id,
                  "cidr": subnet.cidr, "captured_at": now.isoformat(), "collector": src.adapter_name,
                  "collector_requires_network": bool(src.requires_network), "params_used": p.to_dict(),
                  "discovery_scan_id": disc_id, "linkspeed_snapshot_id": ls_id, "source_problems": problems,
                  "duplicates_removed": src.duplicates_removed, "counts": counts}
        record.update(body)
        keep = (list(snaps) + [record])[-p.history_keep:]
        self._store.write(store_name(subnet.subnet_id), {"subnet_id": subnet.subnet_id, "snapshots": keep})
        self._log.info("Topology %s: %s", subnet.cidr, counts)
        return record
