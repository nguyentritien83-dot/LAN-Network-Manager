"""LNM B6 - lop dieu khien cua giao dien (Demo/Fixture mode).

Chi GOI cac service/bao cao da nghiem thu B1-B4 (IntegratedService, integrated_report). Khong viet lai logic Discovery/Link Speed/Topology.
Khong ket noi mang: adapter duy nhat la FixtureAdapter/FixtureSpeedAdapter/FixtureTopologyAdapter; allow_network luon False.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import threading
import time
import traceback
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from lnm.core import config as C
from lnm.core.errors import LnmError
from lnm.core.logging_setup import redact, setup_logging
from lnm.modules.discovery.adapters import FixtureAdapter
from lnm.modules.integration.models import IntegrationError
from lnm.modules.integration.orchestrator import IntegratedService
from lnm.modules.linkspeed.adapters import FixtureSpeedAdapter
from lnm.modules.reports import integrated_report as IR
from lnm.modules.subnets.subnets import SubnetRegistry
from lnm.modules.topology.adapters import FixtureTopologyAdapter
from lnm.storage.json_store import JsonStore

APP_VERSION = "B6-mvp"
MODE_DEMO = "DEMO_FIXTURE"
MODE_OPERATIONAL = "OPERATIONAL"
MODE_INFO = {
    MODE_DEMO: {"label": "Demo/Fixture", "available": True,
                "detail": "Dùng dữ liệu mẫu (fixture). Không quét mạng, không kết nối switch/router, không dùng credential."},
    MODE_OPERATIONAL: {"label": "Operational", "available": False, "status": "NOT AVAILABLE",
                       "detail": "Chưa được nghiệm thu ở B6. Cần adapter vận hành thật và điều kiện do quản trị viên xác nhận; không tự bật."},
}
RUNLOG = "ui_runlog"
UISTATE = "ui_state"
RUNLOG_KEEP = 200
_FIXTURE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")

PROFILES = {
    "single": {"label": "Fixture mẫu – 1 subnet (10.99.0.0/24)", "octets": (0,),
               "note": "Dữ liệu mẫu có sẵn (B2/B2b/B3)."},
    "multi": {"label": "Fixture – 2 subnet dùng chung switch (10.99.0.0/24 và 10.99.1.0/24)", "octets": (0, 1),
              "note": "Subnet thứ hai SUY RA từ fixture mẫu bằng cách đổi dải IP (MAC giữ nguyên): chỉ để minh họa nhiều subnet dùng chung switch, KHÔNG phải dữ liệu mạng thật."},
}


class UiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _local_now() -> datetime:
    return datetime.now(timezone.utc).astimezone()


def _cidr_for(octet: int) -> str:
    return "10.99.%d.0/24" % octet


def _derived_discovery(octet: int, fixture_dir: str = _FIXTURE_DIR) -> Dict[str, Any]:
    with open(os.path.join(fixture_dir, "discovery_scans_10_99_0_0_24.json"), "r", encoding="utf-8-sig") as f:
        raw = f.read()
    return json.loads(raw.replace("10.99.0.", "10.99.%d." % octet))


class AppController:
    def __init__(self, data_dir: str, now_fn: Optional[Callable[[], datetime]] = None, fixture_dir: Optional[str] = None):
        self.data_dir = os.path.abspath(data_dir)
        self.fixture_dir = fixture_dir or _FIXTURE_DIR
        self.store_dir = os.path.join(self.data_dir, "store")
        self.log_dir = os.path.join(self.data_dir, "logs")
        self.reports_dir = os.path.join(self.data_dir, "reports")
        for d in (self.store_dir, self.log_dir, self.reports_dir):
            os.makedirs(d, exist_ok=True)
        self._now = now_fn or _local_now
        self._real_clock = now_fn is None
        self._last_run_sec = 0
        self.log = setup_logging(self.log_dir, name="lnm_ui")
        self.config = C.parse_config({"app_name": "LNM-UI", "data_dir": self.data_dir, "log_dir": self.log_dir, "allow_network": False,
                                      "read_only": True,
                                      "modules": {m: {"enabled": True} for m in ("discovery", "linkspeed", "topology", "integration")}},
                                     base_dir=self.data_dir)
        self.store = JsonStore(self.store_dir, self.config.backup_keep)
        self.registry = SubnetRegistry(self.store)
        self._lock = threading.RLock()
        self._job: Optional[Dict[str, Any]] = None
        self._thread: Optional[threading.Thread] = None
        self._build_adapters()
        self._service = IntegratedService(self.config, self.registry, self.store, self._disc, self._ls, self._tp, logger=self.log)
        self._sync_cursors()
        self._mark_interrupted()
        self.log.info("UI khoi dong, che do %s, du lieu %s", MODE_DEMO, self.data_dir)
        self.monitor()          # B8.2: nap cau hinh giam sat (mac dinh TAT; chi ping khi nguoi dung bat dau hoac da bat tu chay)

    # ------------------------------------------------------------ khoi tao
    def _build_adapters(self) -> None:
        scripts: Dict[str, Any] = {}
        for o in (0, 1):
            d = _derived_discovery(o, self.fixture_dir)
            scripts[d["cidr"]] = d["scans"]
        self._scripts = scripts
        self._disc = FixtureAdapter(scripts)
        self._ls = FixtureSpeedAdapter.from_file(os.path.join(self.fixture_dir, "linkspeed_10_99_0_0_24.json"))
        self._tp = FixtureTopologyAdapter.from_file(os.path.join(self.fixture_dir, "topology_10_99_0_0_24.json"))

    def _sync_cursors(self) -> None:
        """Dua con tro kich ban fixture ve dung vi tri sau cac lan quet da luu (de khoi dong lai khong phat lai lan quet cu)."""
        for sub in self.registry.list():
            scripts = self._scripts.get(sub.cidr)
            if not scripts:
                continue
            try:
                data = self.store.read("scans_" + sub.subnet_id, default=None)
            except LnmError:
                continue
            scans = (data or {}).get("scans") if isinstance(data, dict) else None
            if not scans:
                continue
            last = scans[-1].get("started_at") if isinstance(scans[-1], dict) else None
            idx = next((i for i, s in enumerate(scripts) if s.get("started_at") == last), None)
            self._disc._cursor[sub.cidr] = (idx + 1) if idx is not None else len(scripts)

    def _mark_interrupted(self) -> None:
        try:
            data = self.store.read(RUNLOG, default={"runs": []})
            changed = False
            for r in data.get("runs", []):
                if r.get("state") in ("RUNNING", "PENDING"):
                    r["state"] = "INTERRUPTED"
                    r["finished_at"] = r.get("finished_at") or None
                    r["error"] = {"type": "Interrupted", "message": "Ứng dụng bị đóng/ngắt giữa lúc chạy; kết quả lần chạy này KHÔNG đáng tin cậy."}
                    changed = True
            if changed:
                self.store.write(RUNLOG, data)
        except LnmError:
            pass

    # ------------------------------------------------------------ trang thai
    def state(self) -> Dict[str, Any]:
        st = self._read_state()
        return {"app": "LAN Network Manager", "version": APP_VERSION, "mode": MODE_DEMO, "modes": MODE_INFO, "language_default": "vi",
                "data_dir": self.data_dir, "store_dir": self.store_dir, "log_dir": self.log_dir, "reports_dir": self.reports_dir,
                "allow_network": False, "read_only": True, "profile": st.get("profile"), "profiles": PROFILES,
                "windows_status": "NOT TESTED (chưa có bằng chứng chạy trên Windows thật – xem B5_FINAL_STATUS.md)",
                "job": self.job()}

    def _read_state(self) -> Dict[str, Any]:
        try:
            d = self.store.read(UISTATE, default={})
            return d if isinstance(d, dict) else {}
        except LnmError:
            return {}

    # ------------------------------------------------------------ fixture / subnet
    def select_profile(self, profile: Any) -> Dict[str, Any]:
        if profile not in PROFILES:
            raise UiError(400, "BAD_PROFILE", "Fixture không hợp lệ.")
        with self._lock:
            if self._busy():
                raise UiError(409, "BUSY", "Đang có tác vụ chạy; chờ hoàn tất.")
            have = {s.cidr for s in self.registry.list()}
            for o in PROFILES[profile]["octets"]:
                cidr = _cidr_for(o)
                if cidr not in have:
                    self.registry.add(cidr, "Fixture %s" % cidr)
            self.store.write(UISTATE, {"profile": profile})
            self._sync_cursors()
        self.log.info("Chon fixture %s", profile)
        return self.subnets()

    def subnets(self) -> Dict[str, Any]:
        out = []
        for s in self.registry.list():
            snap = self._latest(s.subnet_id)
            out.append({"subnet_id": s.subnet_id, "cidr": s.cidr, "name": s.name, "exclusions": [str(e) for e in getattr(s, "exclusions", ())],
                        "has_fixture_data": s.cidr in self._scripts,
                        "last_snapshot_id": snap["snapshot_id"] if snap else None, "last_overall": snap["overall_status"] if snap else None})
        return {"subnets": out}

    def add_subnet(self, cidr: Any, name: Any, exclusions: Any) -> Dict[str, Any]:
        with self._lock:
            if self._busy():
                raise UiError(409, "BUSY", "Đang có tác vụ chạy; chờ hoàn tất.")
            try:
                s = self.registry.add(cidr, name, exclusions or ())
            except LnmError as e:
                raise UiError(400, "SUBNET_INVALID", str(e))
        self.log.info("Them subnet %s", s.cidr)
        return self.subnets()

    def set_exclusions(self, subnet_id: Any, exclusions: Any) -> Dict[str, Any]:
        with self._lock:
            if self._busy():
                raise UiError(409, "BUSY", "Đang có tác vụ chạy; chờ hoàn tất.")
            try:
                self.registry.set_exclusions(subnet_id, exclusions or ())
            except LnmError as e:
                raise UiError(400, "SUBNET_INVALID", str(e))
        return self.subnets()

    # ------------------------------------------------------------ chay tac vu (nen, khong treo giao dien)
    def _busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def job(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._job)

    def start_run(self, subnet_ids: Any) -> Dict[str, Any]:
        if not isinstance(subnet_ids, list) or not subnet_ids or not all(isinstance(x, str) for x in subnet_ids) or len(set(subnet_ids)) != len(subnet_ids):
            raise UiError(400, "BAD_SUBNETS", "Chọn ít nhất một subnet (không trùng).")
        known = {s.subnet_id for s in self.registry.list()}
        unknown = [x for x in subnet_ids if x not in known]
        if unknown:
            raise UiError(400, "UNKNOWN_SUBNET", "Subnet không tồn tại: %s" % ", ".join(unknown[:5]))
        with self._lock:
            if self._busy():
                raise UiError(409, "BUSY", "Đang có tác vụ chạy; chỉ chạy một tác vụ tại một thời điểm.")
            now = self._now()
            run_id = "run-" + now.strftime("%Y%m%dT%H%M%S%f")
            self._job = {"run_id": run_id, "state": "RUNNING", "subnet_ids": list(subnet_ids), "started_at": now.isoformat(),
                         "finished_at": None, "kind": "single" if len(subnet_ids) == 1 else "multi", "results": [], "multi_snapshot_id": None,
                         "error": None, "steps": "Discovery -> Link Speed -> Topology -> Integrated Snapshot"}
            self._append_log(self._job)
            t = threading.Thread(target=self._run_job, args=(run_id, list(subnet_ids), now), daemon=True, name="lnm-run")
            self._thread = t
            t.start()
            return copy.deepcopy(self._job)

    def wait(self, timeout: float = 60.0) -> None:
        t = self._thread
        if t is not None:
            t.join(timeout)

    def _run_job(self, run_id: str, subnet_ids: List[str], now: datetime) -> None:
        if self._real_clock:        # snapshot_id co do phan giai 1 giay: hai lan chay cung giay se trung ma -> doi sang giay moi
            end = time.time() + 2.0
            while int(now.timestamp()) <= self._last_run_sec and time.time() < end:
                time.sleep(0.05)
                now = self._now()
            self._last_run_sec = int(now.timestamp())
        results: List[Dict[str, Any]] = []
        multi_id = None
        error = None
        state = "SUCCESS"
        try:
            if len(subnet_ids) == 1:
                snap = self._service.run(subnet_ids[0], now)
                results = [{"subnet_id": subnet_ids[0], "run_status": "RUN", "snapshot_id": snap["snapshot_id"],
                            "overall_status": snap["overall_status"], "reason": None}]
                state = "SUCCESS" if snap["overall_status"] == "COMPLETE" else ("PARTIAL" if snap["overall_status"] == "PARTIAL" else "FAILED")
            else:
                m = self._service.run_multi(subnet_ids, now)
                multi_id = m["snapshot_id"]
                results = [{"subnet_id": e["subnet_id"], "run_status": e["run_status"], "snapshot_id": e["snapshot_id"],
                            "overall_status": e["overall_status"], "reason": e.get("reason")} for e in m["subnet_results"]]
                state = "SUCCESS" if m["overall_status"] == "COMPLETE" else ("PARTIAL" if m["overall_status"] == "PARTIAL" else "FAILED")
        except LnmError as e:
            state, error = "FAILED", {"type": type(e).__name__, "message": redact(str(e))[:500]}
        except Exception as e:                                           # noqa: BLE001 - khong de luong nen chet im lang
            state, error = "FAILED", {"type": type(e).__name__, "message": "Lỗi nội bộ; xem nhật ký."}
            self.log.error("Loi khi chay %s: %s", run_id, redact(traceback.format_exc()))
        fin = self._now()
        with self._lock:
            self._job.update({"state": state, "finished_at": fin.isoformat(), "results": results, "multi_snapshot_id": multi_id, "error": error})
            self._append_log(self._job)
        self.log.info("Chay %s ket thuc: %s", run_id, state)

    def _append_log(self, job: Dict[str, Any]) -> None:
        try:
            data = self.store.read(RUNLOG, default={"runs": []})
            runs = [r for r in data.get("runs", []) if r.get("run_id") != job["run_id"]]
            runs.append(copy.deepcopy(job))
            self.store.write(RUNLOG, {"runs": runs[-RUNLOG_KEEP:]})
        except LnmError as e:
            self.log.error("Khong ghi duoc nhat ky chay: %s", redact(str(e)))

    def history(self) -> Dict[str, Any]:
        try:
            runs = self.store.read(RUNLOG, default={"runs": []}).get("runs", [])
        except LnmError as e:
            return {"runs": [], "problem": redact(str(e))}
        snaps = []
        for s in self.registry.list():
            try:
                for x in self._service.list_snapshots(s.subnet_id):
                    snaps.append(dict(x, subnet_id=s.subnet_id, cidr=s.cidr))
            except LnmError:
                continue
        multi = []
        try:
            multi = self._service.list_multi_snapshots()
        except LnmError:
            pass
        return {"runs": list(reversed(runs)), "snapshots": sorted(snaps, key=lambda x: (x.get("created_at") or ""), reverse=True),
                "multi_snapshots": list(reversed(multi))}

    # ------------------------------------------------------------ doc du lieu
    def _latest(self, subnet_id: str) -> Optional[Dict[str, Any]]:
        try:
            return self._service.get_snapshot(subnet_id)
        except LnmError:
            return None

    def monitor(self) -> Any:
        """B8.2: dich vu giam sat (ping thiet bi do nguoi dung chon). Tao mot lan. Thu muc du lieu: <data>/monitor.json."""
        with self._lock:
            if not hasattr(self, "_monitor"):
                from lnm.modules.monitor.service import MonitorService
                from lnm_ui.pinger import ping_once
                n = self._notify_locked()
                self._monitor = MonitorService(self.data_dir, ping_fn=getattr(self, "monitor_ping_fn", None) or ping_once,
                                               now_fn=None if self._real_clock else self._now, logger=self.log,
                                               on_event=(n.on_event if n is not None else None))
                if self._monitor.autostart:
                    self._monitor.start()
            return self._monitor

    def _notify_locked(self) -> Any:
        """B8.4: bo gui canh bao ra dien thoai (goi bo sung lnm_notify; khong co goi -> None). Tao lazily, mac dinh TAT."""
        if not hasattr(self, "_notify"):
            try:
                from lnm_notify.controller import NotifyController
                self._notify = NotifyController(self.data_dir, logger=self.log)
            except ImportError:
                self._notify = None
        return self._notify

    def notify_status(self) -> Dict[str, Any]:
        with self._lock:
            n = self._notify_locked()
        if n is None:
            return {"state": "NOT_INSTALLED", "installed": False, "message": "Chưa cài gói thông báo điện thoại."}
        return n.status()

    def notify_test(self) -> Dict[str, Any]:
        with self._lock:
            n = self._notify_locked()
        if n is None:
            raise UiError(409, "NOT_INSTALLED", "Chưa cài gói thông báo điện thoại.")
        return n.send_test()

    def bandwidth_doc(self) -> Any:
        """Tai bo dem bang thong (fixture) mot lan; khong co tep -> None (NOT AVAILABLE)."""
        if not hasattr(self, "_bw_doc"):
            import json as _json
            p = os.path.join(self.fixture_dir, "bandwidth_10_99_0_0_24.json")
            try:
                with open(p, "r", encoding="utf-8-sig") as f:
                    self._bw_doc = _json.load(f)
            except (OSError, ValueError):
                self._bw_doc = None
        return self._bw_doc

    def snapshot_view(self, subnet_id: Any) -> Dict[str, Any]:
        """Anh chup moi nhat cua mot subnet + kiem tra toan ven (validate cua B4) + do cu luc xem."""
        known = {s.subnet_id: s for s in self.registry.list()}
        if subnet_id not in known:
            raise UiError(404, "UNKNOWN_SUBNET", "Subnet không tồn tại.")
        snap = self._latest(subnet_id)
        if snap is None:
            return {"available": False, "status": "NOT AVAILABLE", "subnet_id": subnet_id, "cidr": known[subnet_id].cidr,
                    "message": "Chưa có lần chạy nào cho subnet này. Vào 'Chạy quy trình' để chạy với dữ liệu fixture."}
        integrity, report = "OK", None
        try:
            report = IR.build_report(self.store, subnet_id, self._now())
        except LnmError as e:
            integrity = "ERROR: " + redact(str(e))[:300]
        return {"available": True, "subnet_id": subnet_id, "cidr": known[subnet_id].cidr, "snapshot": snap, "integrity": integrity,
                "steps": (report or {}).get("steps"), "viewed_at": self._now().isoformat()}

    def multi_view(self) -> Dict[str, Any]:
        try:
            snaps = self._service.list_multi_snapshots()
        except LnmError as e:
            return {"available": False, "problem": redact(str(e))}
        if not snaps:
            return {"available": False, "status": "NOT AVAILABLE", "message": "Chưa có lần chạy nhiều subnet."}
        try:
            snap = self._service.get_multi_snapshot()
            integrity = "OK"
            try:
                IR.build_multi_report(self.store, self._now())
            except LnmError as e:
                integrity = "ERROR: " + redact(str(e))[:300]
            return {"available": True, "snapshot": snap, "integrity": integrity}
        except LnmError as e:
            return {"available": False, "problem": redact(str(e))}

    # ------------------------------------------------------------ xuat bao cao (khong ghi de: moi lan mot thu muc moi)
    def export(self, scope: Any, subnet_id: Any, fmt: Any) -> Dict[str, Any]:
        if fmt not in ("json", "csv"):
            raise UiError(400, "BAD_FORMAT", "Định dạng phải là json hoặc csv.")
        if scope not in ("subnet", "multi"):
            raise UiError(400, "BAD_SCOPE", "Phạm vi phải là subnet hoặc multi.")
        now = self._now()
        out = os.path.join(self.reports_dir, "export-" + now.strftime("%Y%m%dT%H%M%S%f"))
        try:
            if scope == "multi":
                files = IR.export_multi(self.store, now, out, fmt)
            else:
                if subnet_id not in {s.subnet_id for s in self.registry.list()}:
                    raise UiError(404, "UNKNOWN_SUBNET", "Subnet không tồn tại.")
                files = IR.export(self.store, subnet_id, now, out, fmt)
        except LnmError as e:
            raise UiError(422, "EXPORT_FAILED", redact(str(e))[:300])
        rel = [os.path.relpath(p, self.reports_dir).replace(os.sep, "/") for p in files]
        self.log.info("Xuat bao cao %s (%s): %d tep", scope, fmt, len(rel))
        return {"files": rel}

    def list_reports(self) -> Dict[str, Any]:
        out = []
        for dp, _, fs in os.walk(self.reports_dir):
            for f in fs:
                p = os.path.join(dp, f)
                if f.startswith("."):
                    continue
                out.append({"path": os.path.relpath(p, self.reports_dir).replace(os.sep, "/"), "size": os.path.getsize(p),
                            "modified": datetime.fromtimestamp(os.path.getmtime(p), timezone.utc).astimezone().isoformat()})
        return {"files": sorted(out, key=lambda x: x["path"], reverse=True)}

    def report_path(self, rel: Any) -> str:
        if not isinstance(rel, str) or not rel or "\\" in rel or rel.startswith("/") or ".." in rel.split("/") or "\x00" in rel:
            raise UiError(400, "BAD_PATH", "Đường dẫn báo cáo không hợp lệ.")
        p = os.path.abspath(os.path.join(self.reports_dir, *rel.split("/")))
        try:
            outside = os.path.commonpath([p, self.reports_dir]) != self.reports_dir
        except ValueError:                                   # khac o dia (Windows): coi la ngoai pham vi
            raise UiError(400, "BAD_PATH", "Đường dẫn báo cáo không hợp lệ.")
        if outside or not os.path.isfile(p):
            raise UiError(404, "NOT_FOUND", "Không thấy báo cáo.")
        return p

    def close(self) -> None:
        from lnm.core.logging_setup import shutdown_logging
        self.wait(5)
        if hasattr(self, "_monitor"):
            self._monitor.stop()
        if getattr(self, "_notify", None) is not None:
            self._notify.close()
        shutdown_logging(self.log)
