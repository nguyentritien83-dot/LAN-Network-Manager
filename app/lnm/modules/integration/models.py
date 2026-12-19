"""Mo hinh tich hop (B4): trang thai buoc, trang thai tong the, tham so, loi. Khong chua logic mang."""
from __future__ import annotations

import enum
from dataclasses import dataclass, fields
from typing import Any, Dict

from lnm.core.errors import LnmError
from lnm.core.logging_setup import is_sensitive_key

SCHEMA_VERSION = "1.1"                 # 1.1: them source_ids (ghim nguon theo lan chay); 1.0 van doc duoc
SUPPORTED_SCHEMAS = ("1.0", "1.1")
MULTI_SCHEMA_VERSION = "1.0"           # Integrated Snapshot nhieu subnet
STEPS = ("discovery", "linkspeed", "topology")          # cac buoc module bat buoc (thu tu dieu phoi)
MODULE_STATUS_KEYS = ("configuration",) + STEPS


class IntegrationError(LnmError):
    """Loi tich hop (dau vao/cau hinh/luu tru/anh chup hong)."""


class StepStatus(str, enum.Enum):
    SUCCESS = "SUCCESS"      # chay xong, khong co van de nguon
    PARTIAL = "PARTIAL"      # chay xong nhung du lieu khong day du / co van de nguon
    FAILED = "FAILED"        # loi khi chay
    SKIPPED = "SKIPPED"      # khong chay (module tat, phu thuoc khong dat)


class Overall(str, enum.Enum):
    COMPLETE = "COMPLETE"    # ca ba buoc SUCCESS
    PARTIAL = "PARTIAL"      # it nhat mot buoc co ket qua, nhung khong du ca ba SUCCESS
    FAILED = "FAILED"        # khong buoc nao co ket qua


SUBNET_RUN_VALUES = ("RUN", "REJECTED", "NOT_SAVED")   # trang thai xu ly rieng cua mot subnet trong lan chay nhieu subnet


def multi_overall_from(entries, global_issues: int) -> str:
    """entries: danh sach overall_status cua tung subnet (None neu subnet bi tu choi/khong luu duoc)."""
    got = [e for e in entries if e in (Overall.COMPLETE.value, Overall.PARTIAL.value)]
    if not got:
        return Overall.FAILED.value
    if len(got) == len(entries) and all(e == Overall.COMPLETE.value for e in got) and global_issues == 0:
        return Overall.COMPLETE.value
    return Overall.PARTIAL.value


STEP_VALUES = tuple(s.value for s in StepStatus)
OVERALL_VALUES = tuple(s.value for s in Overall)


def overall_from(statuses: Dict[str, str]) -> str:
    vals = [statuses[s] for s in STEPS]
    if all(v == StepStatus.SUCCESS.value for v in vals):
        return Overall.COMPLETE.value
    if any(v in (StepStatus.SUCCESS.value, StepStatus.PARTIAL.value) for v in vals):
        return Overall.PARTIAL.value
    return Overall.FAILED.value


@dataclass(frozen=True)
class IntegrationParams:
    stale_after_minutes: int = 15
    history_keep: int = 30
    clock_skew_minutes: int = 5

    def __post_init__(self) -> None:
        for f in fields(self):
            v = getattr(self, f.name)
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise IntegrationError("tham so %s phai la so nguyen duong" % f.name)

    @classmethod
    def from_dict(cls, d: Any) -> "IntegrationParams":
        if not isinstance(d, dict):
            raise IntegrationError("tham so phai la doi tuong")
        allowed = {f.name for f in fields(cls)}
        for k in d:
            if is_sensitive_key(k):
                raise IntegrationError("tham so khong duoc chua truong nhay cam: %s" % k)
            if k not in allowed:
                raise IntegrationError("tham so khong ho tro: %s" % k)
        return cls(**d)

    def to_dict(self) -> Dict[str, int]:
        return {f.name: getattr(self, f.name) for f in fields(self)}
