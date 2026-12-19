"""Dang ky va bat/tat module (B1).

Quy tac an toan:
 - Module CHUA khai bao (register) thi luon tat, du cau hinh ghi enabled=true.
 - Moi module phai khai bao ro network_access (true/false), khong co mac dinh.
 - Module truy cap mang chi chay khi: da khai bao + modules.<ten>.enabled=true + allow_network=true (hai khoa).
 - Mot module loi khi khoi dong khong lam hong cac module khac.
"""
from __future__ import annotations

import enum
import logging
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from lnm.core.config import Config
from lnm.core.errors import ModuleError

_NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


class ModuleState(str, enum.Enum):
    DISABLED = "DISABLED"   # tat (mac dinh)
    BLOCKED = "BLOCKED"     # duoc bat nhung bi chan vi allow_network=false
    RUNNING = "RUNNING"
    FAILED = "FAILED"


@dataclass(frozen=True)
class ModuleContext:
    config: Config
    logger: logging.Logger
    store: Any = None


@dataclass(frozen=True)
class ModuleSpec:
    name: str
    network_access: bool                      # bat buoc khai bao, khong co mac dinh
    description: str = ""
    start: Optional[Callable[[ModuleContext], None]] = None
    stop: Optional[Callable[[ModuleContext], None]] = None


class ModuleRegistry:
    def __init__(self, config: Config, logger: Optional[logging.Logger] = None, store: Any = None):
        self._config = config
        self._log = logger or logging.getLogger("lnm")
        self._ctx = ModuleContext(config=config, logger=self._log, store=store)
        self._specs: Dict[str, ModuleSpec] = {}
        self._states: Dict[str, ModuleState] = {}
        self._started: List[str] = []
        self.ignored: List[str] = []   # module co trong cau hinh nhung chua khai bao

    def register(self, spec: ModuleSpec) -> None:
        if not isinstance(spec, ModuleSpec) or not _NAME.match(str(spec.name)):
            raise ModuleError("Khai bao module khong hop le.")
        if not isinstance(spec.network_access, bool):
            raise ModuleError("Module '%s': network_access phai la true/false." % spec.name)
        if spec.name in self._specs:
            raise ModuleError("Module '%s' da duoc khai bao." % spec.name)
        self._specs[spec.name] = spec
        self._states[spec.name] = ModuleState.DISABLED   # mac dinh tat

    def is_declared(self, name: str) -> bool:
        return name in self._specs

    def state(self, name: str) -> ModuleState:
        return self._states.get(name, ModuleState.DISABLED)

    def is_enabled(self, name: str) -> bool:
        return self.state(name) == ModuleState.RUNNING

    def status(self) -> Dict[str, str]:
        return {n: s.value for n, s in self._states.items()}

    def _decide(self, spec: ModuleSpec) -> ModuleState:
        if not self._config.module_enabled(spec.name):
            return ModuleState.DISABLED
        if spec.network_access and not self._config.allow_network:
            return ModuleState.BLOCKED
        return ModuleState.RUNNING

    def start_all(self) -> Dict[str, str]:
        self.ignored = sorted(n for n in self._config.modules if n not in self._specs)
        for n in self.ignored:
            self._log.warning("Module '%s' co trong cau hinh nhung chua khai bao: bo qua (tat).", n)
        for name, spec in self._specs.items():
            decision = self._decide(spec)
            if decision is ModuleState.BLOCKED:
                self._log.warning("Module '%s' truy cap mang bi chan vi allow_network=false.", name)
            if decision is not ModuleState.RUNNING:
                self._states[name] = decision
                continue
            try:
                if spec.start:
                    spec.start(self._ctx)
                self._states[name] = ModuleState.RUNNING
                self._started.append(name)
            except Exception:
                self._states[name] = ModuleState.FAILED
                self._log.exception("Module '%s' khoi dong loi.", name)
        return self.status()

    def stop_all(self) -> None:
        for name in reversed(self._started):
            spec = self._specs[name]
            try:
                if spec.stop:
                    spec.stop(self._ctx)
            except Exception:
                self._log.exception("Module '%s' dung loi.", name)
            self._states[name] = ModuleState.DISABLED
        self._started = []
