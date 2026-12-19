"""Dich vu dieu phoi trung tam (B4): Configuration -> Discovery -> Link Speed -> Topology -> Integrated Snapshot.

 - Chi TAI SU DUNG DiscoveryScanner (B2), LinkSpeedService (B2b), TopologyService (B3); khong sua logic cu.
 - Chi dung fixture/adapter duoc cap; khong truy cap mang. Adapter mang bi chan o buoc kiem tra dau vao (truoc moi buoc).
 - Loi mot buoc KHONG lam mat du lieu cua buoc khac; ket qua tong the PARTIAL/FAILED neu co buoc khong dat.
 - Link Speed phu thuoc Discovery CUA CHINH LAN CHAY; neu Discovery khong co ket qua -> Link Speed SKIPPED (khong dung quet cu).
   Topology doc Discovery/Link Speed moi nhat trong kho (hanh vi B3); neu id da dung khac id cua lan chay nay -> canh bao ro.
 - Luu anh chup bang JsonStore (B1): khoa integrated_<subnet_id>. Lich su hong -> dung truoc khi chay, khong ghi de.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from lnm.core.config import Config
from lnm.core.errors import LnmError, StorageError
from lnm.core.registry import ModuleSpec
from lnm.modules.discovery.adapters import AdapterPolicy, ProbeAdapter
from lnm.modules.discovery.models import parse_aware
from lnm.modules.discovery.scanner import DiscoveryScanner, history_store_name
from lnm.modules.integration import summaries as SM
from lnm.modules.integration.models import (MODULE_STATUS_KEYS, MULTI_SCHEMA_VERSION, SCHEMA_VERSION, STEPS, IntegrationError,
                                            IntegrationParams, StepStatus, multi_overall_from, overall_from)
from lnm.modules.linkspeed.adapters import SpeedAdapter
from lnm.modules.linkspeed.service import LinkSpeedService, store_name as ls_store_name
from lnm.modules.reports import discovery_report as DR
from lnm.modules.subnets.subnets import SubnetRegistry
from lnm.modules.topology.adapters import TopologyAdapter
from lnm.modules.topology.service import TopologyService, store_name as tp_store_name

MODULE_SPEC = ModuleSpec(name="integration", network_access=False,
                         description="Dieu phoi Discovery -> Link Speed -> Topology -> Integrated Snapshot (du lieu mau)")


def store_name(subnet_id: str) -> str:
    return "integrated_" + subnet_id


def read_snapshots(store: Any, subnet_id: str) -> List[Any]:
    try:
        data = store.read(store_name(subnet_id), default=None)
    except StorageError as e:
        raise IntegrationError("khong doc duoc lich su Integrated Snapshot: %s" % e)
    if data is None:
        return []
    if not isinstance(data, dict) or not isinstance(data.get("snapshots"), list):
        raise IntegrationError("tep lich su Integrated Snapshot hong (sai cau truc); dung, khong ghi de")
    return data["snapshots"]


def _err(step: str, e: BaseException) -> Dict[str, str]:
    msg = str(e) if isinstance(e, LnmError) else "loi noi bo (%s)" % type(e).__name__
    return {"step": step, "type": type(e).__name__, "message": msg}


def multi_store_name() -> str:
    return "integrated_multi"


def read_multi_snapshots(store: Any) -> List[Any]:
    try:
        data = store.read(multi_store_name(), default=None)
    except StorageError as e:
        raise IntegrationError("khong doc duoc lich su Integrated Snapshot nhieu subnet: %s" % e)
    if data is None:
        return []
    if not isinstance(data, dict) or not isinstance(data.get("snapshots"), list):
        raise IntegrationError("tep lich su Integrated Snapshot nhieu subnet hong (sai cau truc); dung, khong ghi de")
    return data["snapshots"]


class PinnedStore:
    """Kho 'nhin ghim' (B4): chi cho dich vu ben duoi (Topology B3) thay DUNG ban ghi nguon cua lan chay hien tai.

    pins = {ten_kho: (khoa_danh_sach, khoa_id, id_ghim | None)}.
     - id_ghim co gia tri: danh sach bi cat den het ban ghi co id do (ban ghi do thanh 'moi nhat'); ban ghi moi hon bi AN.
     - id_ghim = None (nguon khong thuoc lan chay nay): kho do bi AN HOAN TOAN (doc ra rong) -> khong dung du lieu cu.
     - ghi/doc cac kho khac: chuyen thang xuong kho that. Khong bao gio sua du lieu trong kho that.
    Day la lop tich hop cua B4; khong sua logic B2/B2b/B3.
    """

    def __init__(self, real: Any, pins: Dict[str, Any]):
        self._real = real
        self._pins = pins

    def has_pinned(self, name: str) -> bool:
        key, idk, pid = self._pins[name]
        data = self._real.read(name, default=None)
        return isinstance(data, dict) and isinstance(data.get(key), list) and any(
            isinstance(x, dict) and x.get(idk) == pid for x in data[key])

    def read(self, name: str, default: Any = None) -> Any:
        spec = self._pins.get(name)
        data = self._real.read(name, default)
        if spec is None:
            return data
        key, idk, pid = spec
        if pid is None:
            return default
        if not isinstance(data, dict) or not isinstance(data.get(key), list):
            return data                                   # cau truc hong: de nguoi tieu thu bao loi nhu binh thuong
        items = data[key]
        for i, it in enumerate(items):
            if isinstance(it, dict) and it.get(idk) == pid:
                out = dict(data)
                out[key] = items[: i + 1]
                return out
        return default                                    # khong thay ban ghi ghim -> an (orchestrator kiem tra truoc khi chay)

    def write(self, name: str, data: Any) -> None:
        return self._real.write(name, data)

    def __getattr__(self, item: str) -> Any:
        return getattr(self._real, item)


class IntegratedService:
    def __init__(self, config: Config, registry: SubnetRegistry, store: Any, discovery_adapter: ProbeAdapter,
                 speed_adapter: SpeedAdapter, topology_adapter: TopologyAdapter, params: Optional[IntegrationParams] = None,
                 network_adapters_allowed: Any = (), logger: Optional[logging.Logger] = None):
        self._config = config
        self._registry = registry
        self._store = store
        self._adapters = {"discovery": discovery_adapter, "linkspeed": speed_adapter, "topology": topology_adapter}
        self._params = params or IntegrationParams()
        self._allowed = network_adapters_allowed
        self._log = logger or logging.getLogger("lnm")
        allow = config.allow_network
        self._svc = {
            "discovery": DiscoveryScanner(registry, store, discovery_adapter, None, allow, network_adapters_allowed, self._log),
            "linkspeed": LinkSpeedService(registry, store, speed_adapter, None, allow, network_adapters_allowed, self._log),
            "topology": TopologyService(registry, store, topology_adapter, None, allow, network_adapters_allowed, self._log)}

    # ------------------------------------------------------------------ doc lai
    def list_snapshots(self, subnet_id: str) -> List[Dict[str, Any]]:
        sub = self._registry.get(subnet_id)
        return [{"snapshot_id": s.get("snapshot_id"), "created_at": s.get("created_at"), "overall_status": s.get("overall_status")}
                for s in read_snapshots(self._store, sub.subnet_id) if isinstance(s, dict)]

    def get_snapshot(self, subnet_id: str, snapshot_id: Optional[str] = None) -> Dict[str, Any]:
        sub = self._registry.get(subnet_id)
        snaps = read_snapshots(self._store, sub.subnet_id)
        if snapshot_id is None:
            if not snaps:
                raise IntegrationError("chua co Integrated Snapshot cho '%s'" % sub.subnet_id)
            return snaps[-1]
        for s in snaps:
            if isinstance(s, dict) and s.get("snapshot_id") == snapshot_id:
                return s
        raise IntegrationError("khong tim thay Integrated Snapshot '%s'" % snapshot_id)


    # ------------------------------------------------------------------ nhieu subnet dung chung switch
    def list_multi_snapshots(self) -> List[Dict[str, Any]]:
        return [{"snapshot_id": s.get("snapshot_id"), "created_at": s.get("created_at"), "overall_status": s.get("overall_status")}
                for s in read_multi_snapshots(self._store) if isinstance(s, dict)]

    def get_multi_snapshot(self, snapshot_id: Optional[str] = None) -> Dict[str, Any]:
        snaps = read_multi_snapshots(self._store)
        if snapshot_id is None:
            if not snaps:
                raise IntegrationError("chua co Integrated Snapshot nhieu subnet")
            return snaps[-1]
        for s in snaps:
            if isinstance(s, dict) and s.get("snapshot_id") == snapshot_id:
                return s
        raise IntegrationError("khong tim thay Integrated Snapshot nhieu subnet '%s'" % snapshot_id)

    def run_multi(self, subnet_ids: Any, now: datetime) -> Dict[str, Any]:
        """Mot lan chay tich hop cho NHIEU subnet. Moi subnet chay doc lap (Discovery -> Link Speed -> Topology, nguon duoc GHIM theo
        tung subnet) va co Integrated Snapshot rieng (luu nhu run()); sau do hop nhat toan cuc (danh tinh thiet bi theo MAC, quan he
        thiet bi-subnet-switch-port). Loi/tu choi cua mot subnet khong lam mat du lieu cua subnet khac."""
        enabled = self._global_preflight(now)
        if (not isinstance(subnet_ids, (list, tuple)) or not subnet_ids or any(not isinstance(x, str) or not x for x in subnet_ids)
                or len(set(subnet_ids)) != len(subnet_ids)):
            raise IntegrationError("danh sach subnet phai la danh sach khong rong, khong trung, gom chuoi")
        msnaps = read_multi_snapshots(self._store)                 # lich su hong -> dung truoc khi chay
        prev = []
        for s in msnaps:
            if isinstance(s, dict) and isinstance(s.get("created_at"), str):
                try:
                    prev.append(parse_aware(s["created_at"]))
                except (ValueError, TypeError):
                    pass
        if prev and now <= max(prev):
            raise IntegrationError("thoi diem chay khong lon hon anh chup nhieu subnet truoc; khong chay")
        p = self._params
        entries: List[Dict[str, Any]] = []
        subs: Dict[str, Dict[str, Any]] = {}
        errors: List[Dict[str, str]] = []
        warnings: List[Dict[str, str]] = []
        for sid in subnet_ids:
            try:
                subnet, snaps = self._subnet_preflight(sid, now)
            except Exception as e:                                   # noqa: BLE001
                errors.append(_err("subnet:" + sid, e))
                warnings.append({"step": "subnet:" + sid, "code": "SUBNET_REJECTED", "detail": type(e).__name__})
                entries.append({"subnet_id": sid, "cidr": None, "run_status": "REJECTED", "snapshot_id": None, "overall_status": None,
                                "reason": type(e).__name__, "module_status": None, "source_ids": None})
                continue
            snap = self._execute(subnet, enabled, now)
            try:
                self._save(subnet, snaps, snap)
            except IntegrationError as e:
                errors.append(_err("subnet:" + sid, e))
                warnings.append({"step": "subnet:" + sid, "code": "SUBNET_SNAPSHOT_NOT_SAVED", "detail": sid})
                entries.append({"subnet_id": sid, "cidr": subnet.cidr, "run_status": "NOT_SAVED", "snapshot_id": None, "overall_status": None,
                                "reason": "StorageFailure", "module_status": {k: v["status"] for k, v in snap["module_status"].items()},
                                "source_ids": snap["source_ids"]})
                continue
            subs[sid] = snap
            entries.append({"subnet_id": sid, "cidr": subnet.cidr, "run_status": "RUN", "snapshot_id": snap["snapshot_id"],
                            "overall_status": snap["overall_status"], "reason": None,
                            "module_status": {k: v["status"] for k, v in snap["module_status"].items()}, "source_ids": snap["source_ids"]})
        g = SM.build_global(subs)
        warnings += g["warnings"]
        overall = multi_overall_from([e["overall_status"] for e in entries], g["issues"])
        gd = g["global_devices"]
        summary = {"subnets_requested": len(subnet_ids), "subnets_run": len(subs),
                   "subnets_rejected_or_not_saved": len(entries) - len(subs),
                   "global_devices": len(gd), "device_memberships": sum(len(d["memberships"]) for d in gd),
                   "devices_in_multiple_subnets": sum(1 for d in gd if len(d["subnets"]) > 1),
                   "infrastructure_devices": len(g["infrastructure_devices"]), "relations": len(g["relations"]),
                   "switches_related_to_multiple_subnets": sum(1 for v in g["switch_subnets"].values() if len(v) > 1)}
        scope = dict(g["scope"], requested_subnet_ids=list(subnet_ids))
        snap = {"schema_version": MULTI_SCHEMA_VERSION, "kind": "MULTI_SUBNET",
                "snapshot_id": "intm-%s" % now.strftime("%Y%m%dT%H%M%S%z"), "created_at": now.isoformat(), "subnet_scope": scope,
                "params_used": p.to_dict(), "subnet_results": entries, "shared_topology": g["shared_topology"], "global_devices": gd,
                "infrastructure_devices": g["infrastructure_devices"], "relations": g["relations"], "switch_subnets": g["switch_subnets"],
                "subnet_switches": g["subnet_switches"], "summary": summary,
                "loop_assessment": {"state": "NOT_EVALUATED", "note": "B4 chua phat hien loop"},
                "warnings": warnings, "errors": errors, "overall_status": overall}
        keep = (list(msnaps) + [snap])[-p.history_keep:]
        try:
            self._store.write(multi_store_name(), {"snapshots": keep})
        except StorageError as e:
            raise IntegrationError("khong ghi duoc Integrated Snapshot nhieu subnet (snapshot tung subnet da luu rieng): %s" % e)
        self._log.info("Integrated multi: overall=%s %s", overall, summary)
        return snap

    # ------------------------------------------------------------------ chay
    def _global_preflight(self, now: datetime) -> Dict[str, bool]:
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise IntegrationError("thoi diem chay phai co mui gio")
        cfg = self._config
        if cfg.read_only is not True:
            raise IntegrationError("cau hinh phai read_only=true")
        if not cfg.module_enabled("integration"):
            raise IntegrationError("module 'integration' dang tat trong cau hinh")
        enabled = {s: cfg.module_enabled(s) for s in STEPS}
        if not any(enabled.values()):
            raise IntegrationError("khong co module nguon nao duoc bat (discovery/linkspeed/topology)")
        policy = AdapterPolicy(cfg.allow_network, self._allowed)
        for ad in self._adapters.values():
            policy.check(ad)                                       # adapter mang bi chan TRUOC khi chay bat ky buoc nao
        return enabled

    def _subnet_preflight(self, subnet_id: str, now: datetime):
        subnet = self._registry.get(subnet_id)
        snaps = read_snapshots(self._store, subnet.subnet_id)      # lich su hong -> dung, chua chay gi
        prev = []
        for s in snaps:
            if isinstance(s, dict) and isinstance(s.get("created_at"), str):
                try:
                    prev.append(parse_aware(s["created_at"]))
                except (ValueError, TypeError):
                    pass
        if prev and now <= max(prev):
            raise IntegrationError("thoi diem chay khong lon hon anh chup tich hop truoc; khong chay")
        return subnet, snaps

    def _preflight(self, subnet_id: str, now: datetime):
        enabled = self._global_preflight(now)
        subnet, snaps = self._subnet_preflight(subnet_id, now)
        return subnet, enabled, snaps

    def _save(self, subnet: Any, snaps: List[Any], snap: Dict[str, Any]) -> None:
        keep = (list(snaps) + [snap])[-self._params.history_keep:]
        try:
            self._store.write(store_name(subnet.subnet_id), {"subnet_id": subnet.subnet_id, "snapshots": keep})
        except StorageError as e:
            raise IntegrationError("khong ghi duoc Integrated Snapshot (du lieu cua tung module da luu rieng): %s" % e)

    def run(self, subnet_id: str, now: datetime) -> Dict[str, Any]:
        subnet, enabled, snaps = self._preflight(subnet_id, now)
        snap = self._execute(subnet, enabled, now)
        self._save(subnet, snaps, snap)
        self._log.info("Integrated %s: overall=%s", subnet.cidr, snap["overall_status"])
        return snap

    def _execute(self, subnet: Any, enabled: Dict[str, bool], now: datetime) -> Dict[str, Any]:
        p = self._params
        horizon = now + timedelta(minutes=p.clock_skew_minutes)
        status: Dict[str, Dict[str, Any]] = {"configuration": {"status": StepStatus.SUCCESS.value, "reason": None, "record_id": None,
                                                                 "observed_at": None}}
        results: Dict[str, Optional[Dict[str, Any]]] = {s: None for s in STEPS}
        warnings: List[Dict[str, str]] = []
        errors: List[Dict[str, str]] = []

        def mark(step: str, st: StepStatus, reason: Optional[str], rid: Optional[str] = None, obs: Optional[str] = None) -> None:
            status[step] = {"status": st.value, "reason": reason, "record_id": rid, "observed_at": obs}

        def warn(step: str, code: str, detail: str) -> None:
            warnings.append({"step": step, "code": code, "detail": detail})

        # ---------------- Discovery
        if not enabled["discovery"]:
            mark("discovery", StepStatus.SKIPPED, "MODULE_DISABLED")
        else:
            try:
                rec = self._svc["discovery"].run_scan(subnet.subnet_id)
                rep = DR.build_report(self._store, subnet.subnet_id)
                if rep["scan_id"] != rec["scan_id"]:
                    raise IntegrationError("ket qua Discovery doc lai khong khop ban ghi vua quet")
                results["discovery"] = {"module": "discovery", "source_ref": {"store": history_store_name(subnet.subnet_id), "id": rec["scan_id"]},
                                        "scan_id": rec["scan_id"], "cidr": rec["cidr"], "started_at": rec["started_at"],
                                        "finished_at": rec["finished_at"], "adapter": rec["adapter"],
                                        "adapter_requires_network": rec["adapter_requires_network"], "complete": rec["complete"],
                                        "arp_available": rec["arp_available"], "stats": rec["stats"], "summary": rec["summary"],
                                        "rows": rep["rows"]}
                reasons = []
                if not rec["complete"]:
                    reasons.append("DISCOVERY_INCOMPLETE")
                if rec["stats"].get("probe_error_count", 0) > 0:
                    reasons.append("PROBE_ERRORS")
                if parse_aware(rec["finished_at"]) > horizon:
                    reasons.append("DISCOVERY_TIME_IN_FUTURE")
                for r in reasons:
                    warn("discovery", r, rec["scan_id"])
                mark("discovery", StepStatus.PARTIAL if reasons else StepStatus.SUCCESS, ",".join(reasons) or None,
                     rec["scan_id"], rec["finished_at"])
            except Exception as e:                                   # noqa: BLE001 - moi loi cua buoc duoc ghi nhan, khong lan sang buoc khac
                errors.append(_err("discovery", e))
                mark("discovery", StepStatus.FAILED, type(e).__name__)
        disc_ok = status["discovery"]["status"] in (StepStatus.SUCCESS.value, StepStatus.PARTIAL.value)

        # ---------------- Link Speed
        if not enabled["linkspeed"]:
            mark("linkspeed", StepStatus.SKIPPED, "MODULE_DISABLED")
        elif not disc_ok:
            mark("linkspeed", StepStatus.SKIPPED, "DEPENDENCY_DISCOVERY_NOT_AVAILABLE")
            warn("linkspeed", "DEPENDENCY_DISCOVERY_NOT_AVAILABLE", "khong chay Link Speed tren quet Discovery cu")
        else:
            try:
                rec = self._svc["linkspeed"].run(subnet.subnet_id, now)
                if rec["discovery_scan_id"] != results["discovery"]["scan_id"]:
                    raise IntegrationError("Link Speed dung Discovery khac lan chay nay")
                results["linkspeed"] = {"module": "linkspeed", "source_ref": {"store": ls_store_name(subnet.subnet_id), "id": rec["snapshot_id"]},
                                        "snapshot_id": rec["snapshot_id"], "captured_at": rec["captured_at"],
                                        "discovery_scan_id": rec["discovery_scan_id"], "collector": rec["collector"],
                                        "collector_requires_network": rec["collector_requires_network"],
                                        "switch_scope": rec["switch_scope"], "source_problems": rec["source_problems"],
                                        "summary": rec["summary"], "devices": rec["devices"]}
                reasons = []
                if rec["source_problems"]:
                    reasons.append("SOURCE_PROBLEMS")
                if rec["switch_scope"]["in_scope_unread"] > 0:
                    reasons.append("SWITCH_MAC_TABLE_NOT_READ")
                for r in reasons:
                    warn("linkspeed", r, rec["snapshot_id"])
                mark("linkspeed", StepStatus.PARTIAL if reasons else StepStatus.SUCCESS, ",".join(reasons) or None,
                     rec["snapshot_id"], rec["captured_at"])
            except Exception as e:                                   # noqa: BLE001
                errors.append(_err("linkspeed", e))
                mark("linkspeed", StepStatus.FAILED, type(e).__name__)
        ls_ok = status["linkspeed"]["status"] in (StepStatus.SUCCESS.value, StepStatus.PARTIAL.value)

        # ---------------- Topology (GHIM nguon theo lan chay hien tai)
        d_pin = results["discovery"]["scan_id"] if results["discovery"] else None
        l_pin = results["linkspeed"]["snapshot_id"] if results["linkspeed"] else None
        if not enabled["topology"]:
            mark("topology", StepStatus.SKIPPED, "MODULE_DISABLED")
        else:
            try:
                pins = {history_store_name(subnet.subnet_id): ("scans", "scan_id", d_pin),
                        ls_store_name(subnet.subnet_id): ("snapshots", "snapshot_id", l_pin)}
                view = PinnedStore(self._store, pins)
                for nm, (_k, _i, pid) in pins.items():
                    if pid is not None and not view.has_pinned(nm):
                        raise IntegrationError("PIN_SOURCE_NOT_FOUND: khong thay ban ghi nguon %s trong kho %s" % (pid, nm))
                allow = self._config.allow_network
                tsvc = TopologyService(self._registry, view, self._adapters["topology"], None, allow, self._allowed, self._log)
                rec = tsvc.run(subnet.subnet_id, now)
                if rec["discovery_scan_id"] != d_pin or rec["linkspeed_snapshot_id"] != l_pin:
                    raise IntegrationError("PIN_VIOLATION: Topology dung nguon (%s, %s) khac nguon cua lan chay (%s, %s)" % (
                        rec["discovery_scan_id"], rec["linkspeed_snapshot_id"], d_pin, l_pin))
                results["topology"] = dict(rec, module="topology", source_ref={"store": tp_store_name(subnet.subnet_id), "id": rec["snapshot_id"]})
                reasons = []
                if rec["source_problems"]:
                    reasons.append("SOURCE_PROBLEMS")
                    warn("topology", "SOURCE_PROBLEMS", rec["snapshot_id"])
                if d_pin is None:
                    reasons.append("DISCOVERY_NOT_AVAILABLE_FOR_THIS_RUN")
                    warn("topology", "DISCOVERY_NOT_AVAILABLE_FOR_THIS_RUN", "Topology chay KHONG co Discovery (khong dung quet cu)")
                if l_pin is None:
                    reasons.append("LINKSPEED_NOT_AVAILABLE_FOR_THIS_RUN")
                    warn("topology", "LINKSPEED_NOT_AVAILABLE_FOR_THIS_RUN", "Topology chay KHONG co Link Speed (khong dung anh chup cu)")
                mark("topology", StepStatus.PARTIAL if reasons else StepStatus.SUCCESS, ",".join(reasons) or None,
                     rec["snapshot_id"], rec["captured_at"])
            except Exception as e:                                   # noqa: BLE001
                errors.append(_err("topology", e))
                mark("topology", StepStatus.FAILED, type(e).__name__)

        # ---------------- Integrated Snapshot
        disc, ls, tp = results["discovery"], results["linkspeed"], results["topology"]
        unified = SM.build_unified(disc, ls, tp)
        for u in unified:
            for f in u["flags"]:
                if f in (SM.FLAG_SPEED_NOT_ATTACHED, SM.FLAG_PORT_MISMATCH):
                    warn("integration", f, u["ip"])
        for c in (tp or {}).get("conflicts", []):
            if c.get("type") == "LINK_SPEED_PORT_MISMATCH":
                warn("topology", "LINK_SPEED_PORT_MISMATCH", str(c.get("detail", ""))[:200])
        summ = SM.build_summaries(disc, ls, tp, unified)
        quality = SM.build_quality(disc, ls, tp, unified, now, p.stale_after_minutes, parse_aware)
        for k, v in quality["inputs"].items():
            if v and v["freshness_at_creation"] == "STALE":
                warn(k, "INPUT_STALE_AT_CREATION", "%s quan sat luc %s, cu hon %d phut so voi thoi diem chay" % (k, v["observed_at"], p.stale_after_minutes))
        overall = overall_from({k: status[k]["status"] for k in MODULE_STATUS_KEYS})
        snap = {
            "schema_version": SCHEMA_VERSION,
            "snapshot_id": "int-%s-%s" % (subnet.subnet_id, now.strftime("%Y%m%dT%H%M%S%z")),
            "created_at": now.isoformat(),
            "subnet_scope": {"subnet_ids": [subnet.subnet_id], "cidrs": [subnet.cidr]},
            "params_used": p.to_dict(),
            "adapters": {k: {"name": a.name, "requires_network": bool(a.requires_network)} for k, a in self._adapters.items()},
            "source_ids": {"discovery_scan_id": d_pin, "linkspeed_snapshot_id": l_pin,
                           "topology_snapshot_id": tp["snapshot_id"] if tp else None,
                           "topology_inputs": {"discovery_scan_id": tp["discovery_scan_id"] if tp else None,
                                               "linkspeed_snapshot_id": tp["linkspeed_snapshot_id"] if tp else None},
                           "pinned": True},
            "discovery_result": disc, "linkspeed_result": ls, "topology_result": tp,
            "unified_devices": unified,
            "device_summary": summ["device_summary"], "ip_summary": summ["ip_summary"], "mac_summary": summ["mac_summary"],
            "link_summary": summ["link_summary"], "port_summary": summ["port_summary"],
            "loop_assessment": {"state": "NOT_EVALUATED",
                                "note": "B4 chua trien khai phat hien loop; ghi chu chu trinh do thi KHONG phai canh bao loop"},
            "warnings": warnings, "errors": errors, "data_quality": quality, "module_status": status, "overall_status": overall,
        }
        return snap
