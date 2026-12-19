"""B8 Alert Center (nhom 3). HAM THUAN + doi tuong trong bo nho; khong I/O, khong mang, khong tac dong thiet bi.

Muc do (severity) va nguong la TAM (PROVISIONAL): chua co nguong duoc duyet. Moi canh bao mang provisional=True.
Vong doi: NEW -> ACKNOWLEDGED -> RESOLVED (khong nhay coc, RESOLVED la cuoi). Chong trung: cung (type, subject) dang mo
(NEW/ACKNOWLEDGED) thi chi tang occurrences; sau khi RESOLVED, tai phat sinh se tao canh bao moi.
Bang chung la bat buoc; truong nhay cam (mat khau, token, community, ...) bi che truoc khi luu.
"""
import copy
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

CATALOG: Dict[str, str] = {            # PROVISIONAL
    "IP_CONFLICT": "HIGH",
    "MAC_MOVE": "MEDIUM",
    "MAC_CONFLICT": "HIGH",
    "TOPOLOGY_CONFLICT": "HIGH",
    "LOOP_CONFIRMED": "CRITICAL",
    "DEVICE_UNREACHABLE": "HIGH",
    "EVIDENCE_INSUFFICIENT": "INFO",
}
STATUSES = ("NEW", "ACKNOWLEDGED", "RESOLVED")
TRANSITIONS = {"NEW": {"ACKNOWLEDGED"}, "ACKNOWLEDGED": {"RESOLVED"}, "RESOLVED": set()}
_SECRET_KEY = re.compile(r"(passw|secret|token|community|authkey|privkey|credential|api[_-]?key)", re.I)


class AlertError(ValueError):
    pass


def redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: ("***" if _SECRET_KEY.search(str(k)) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(v) for v in obj]
    return obj


def classify_connectivity(history: Sequence[Mapping[str, Any]], previously_seen: bool, switch_data_ok: bool,
                          unreachable_threshold: Optional[int]) -> Optional[str]:
    """Tra DEVICE_UNREACHABLE, EVIDENCE_INSUFFICIENT hoac None.
    unreachable_threshold BAT BUOC (chua co nguong duoc duyet; nguoi goi truyen gia tri TAM)."""
    if unreachable_threshold is None or isinstance(unreachable_threshold, bool) or unreachable_threshold < 1:
        raise AlertError("unreachable_threshold phai la so nguyen duong (TAM, chua duoc duyet)")
    if not history:
        return "EVIDENCE_INSUFFICIENT"
    last = history[-1]
    if not (last.get("probe_ok") and last.get("arp_ok")) or not switch_data_ok:
        return "EVIDENCE_INSUFFICIENT"
    run = 0
    for o in reversed(history):
        if o.get("probe_ok") and o.get("arp_ok") and not o.get("responded"):
            run += 1
        else:
            break
    if previously_seen and run >= unreachable_threshold:
        return "DEVICE_UNREACHABLE"
    return None


class AlertCenter:
    def __init__(self) -> None:
        self._alerts: Dict[str, Dict[str, Any]] = {}
        self._seq = 0

    def raise_alert(self, alert_type: str, subject: str, source: str, evidence: Sequence[Mapping[str, Any]], ts: str) -> Tuple[str, bool]:
        """Tra (alert_id, la_trung)."""
        if alert_type not in CATALOG:
            raise AlertError("loai canh bao khong hop le")
        if not isinstance(subject, str) or not subject:
            raise AlertError("canh bao can doi tuong (subject)")
        if not evidence:
            raise AlertError("canh bao can bang chung")
        key = alert_type + "|" + subject
        clean = redact(list(evidence))
        for a in self._alerts.values():
            if a["dedup_key"] == key and a["status"] in ("NEW", "ACKNOWLEDGED"):
                a["occurrences"] += 1
                a["last_seen"] = ts
                for ev in clean:
                    if ev not in a["evidence"]:
                        a["evidence"].append(ev)
                return a["id"], True
        self._seq += 1
        aid = "ALR-%05d" % self._seq
        self._alerts[aid] = {"id": aid, "type": alert_type, "severity": CATALOG[alert_type], "provisional": True,
                             "subject": subject, "source": source, "status": "NEW", "first_seen": ts, "last_seen": ts,
                             "occurrences": 1, "evidence": clean, "dedup_key": key, "history": [["NEW", ts]]}
        return aid, False

    def _move(self, aid: str, new: str, ts: str) -> None:
        a = self._alerts[aid]
        if new not in TRANSITIONS[a["status"]]:
            raise AlertError("chuyen trang thai khong hop le: %s -> %s" % (a["status"], new))
        a["status"] = new
        a["history"].append([new, ts])

    def acknowledge(self, aid: str, ts: str) -> None:
        self._move(aid, "ACKNOWLEDGED", ts)

    def resolve(self, aid: str, ts: str) -> None:
        self._move(aid, "RESOLVED", ts)

    def get(self, aid: str) -> Dict[str, Any]:
        return copy.deepcopy(self._alerts[aid])

    def list(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        return [copy.deepcopy(a) for a in self._alerts.values() if status is None or a["status"] == status]

    def to_dict(self) -> Dict[str, Any]:
        return {"seq": self._seq, "alerts": copy.deepcopy(list(self._alerts.values()))}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "AlertCenter":
        c = cls()
        c._seq = int(d["seq"])
        for a in d["alerts"]:
            if a["status"] not in STATUSES or a["type"] not in CATALOG:
                raise AlertError("du lieu canh bao khong hop le")
            c._alerts[a["id"]] = copy.deepcopy(a)
        return c
