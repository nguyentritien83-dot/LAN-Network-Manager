"""Doc va kiem tra cau hinh LNM prototype (B1).

Nguyen tac: mac dinh an toan - chi doc, KHONG cho phep module truy cap mang (allow_network=false),
moi module mac dinh TAT. Cau hinh khong duoc chua bi mat (mat khau, khoa, token, community...).
Thong bao loi chi neu TEN truong, khong bao gio neu gia tri.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict

from lnm.core.errors import ConfigError
from lnm.core.logging_setup import is_sensitive_key

_TOP_KEYS = {"app_name", "data_dir", "log_dir", "log_level", "read_only", "allow_network",
             "backup_keep", "modules"}
_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_MODULE_NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


@dataclass(frozen=True)
class Config:
    app_name: str = "LNM-proto"
    data_dir: str = "data"
    log_dir: str = "logs"
    log_level: str = "INFO"
    read_only: bool = True
    allow_network: bool = False
    backup_keep: int = 5
    modules: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def module_enabled(self, name: str) -> bool:
        """Module chua khai bao trong cau hinh => False (mac dinh tat)."""
        entry = self.modules.get(name)
        return bool(entry and entry.get("enabled") is True)


def _find_sensitive(obj: Any, path: str = "") -> str:
    """Tra ve duong dan cua truong nhay cam dau tien (chi TEN, khong gia tri), hoac ''."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            here = (path + "." + str(k)) if path else str(k)
            if is_sensitive_key(k):
                return here
            found = _find_sensitive(v, here)
            if found:
                return found
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found = _find_sensitive(v, "%s[%d]" % (path, i))
            if found:
                return found
    return ""


def parse_config(raw: Any, base_dir: str = ".") -> Config:
    if not isinstance(raw, dict):
        raise ConfigError("Cau hinh phai la mot doi tuong JSON.")
    bad = _find_sensitive(raw)
    if bad:
        raise ConfigError("Cau hinh khong duoc chua bi mat; truong bi tu choi: %s" % bad)
    unknown = sorted(set(raw) - _TOP_KEYS)
    if unknown:
        raise ConfigError("Truong cau hinh khong ho tro: %s" % ", ".join(unknown))

    d = Config()
    app_name = raw.get("app_name", d.app_name)
    data_dir = raw.get("data_dir", d.data_dir)
    log_dir = raw.get("log_dir", d.log_dir)
    log_level = str(raw.get("log_level", d.log_level)).upper()
    read_only = raw.get("read_only", d.read_only)
    allow_network = raw.get("allow_network", d.allow_network)
    backup_keep = raw.get("backup_keep", d.backup_keep)
    modules_raw = raw.get("modules", {})

    for key, val in (("app_name", app_name), ("data_dir", data_dir), ("log_dir", log_dir)):
        if not isinstance(val, str) or not val.strip():
            raise ConfigError("Truong '%s' phai la chuoi khong rong." % key)
    if log_level not in _LEVELS:
        raise ConfigError("log_level phai la mot trong: %s" % ", ".join(sorted(_LEVELS)))
    if not isinstance(read_only, bool):
        raise ConfigError("read_only phai la true/false.")
    if read_only is not True:
        raise ConfigError("Prototype chi ho tro read_only=true.")
    if not isinstance(allow_network, bool):
        raise ConfigError("allow_network phai la true/false.")
    if isinstance(backup_keep, bool) or not isinstance(backup_keep, int) or not (1 <= backup_keep <= 50):
        raise ConfigError("backup_keep phai la so nguyen tu 1 den 50.")
    if not isinstance(modules_raw, dict):
        raise ConfigError("'modules' phai la mot doi tuong.")

    modules: Dict[str, Dict[str, Any]] = {}
    for name, entry in modules_raw.items():
        if not _MODULE_NAME.match(str(name)):
            raise ConfigError("Ten module khong hop le: %r" % (name,))
        if not isinstance(entry, dict) or set(entry) - {"enabled"}:
            raise ConfigError("Module '%s': chi chap nhan {\"enabled\": true/false}." % name)
        if "enabled" in entry and not isinstance(entry["enabled"], bool):
            raise ConfigError("Module '%s': enabled phai la true/false." % name)
        modules[name] = {"enabled": entry.get("enabled", False)}

    def resolve(p: str) -> str:
        return p if os.path.isabs(p) else os.path.normpath(os.path.join(base_dir, p))

    return Config(app_name=app_name, data_dir=resolve(data_dir), log_dir=resolve(log_dir),
                  log_level=log_level, read_only=True, allow_network=allow_network,
                  backup_keep=backup_keep, modules=modules)


def load_config(path: str) -> Config:
    """Doc config.json; duong dan tuong doi (data_dir, log_dir) tinh theo thu muc chua tep cau hinh."""
    if not os.path.isfile(path):
        raise ConfigError("Khong thay tep cau hinh: %s" % path)
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            raw = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ConfigError("Tep cau hinh khong phai JSON hop le (%s)." % type(e).__name__)
    return parse_config(raw, base_dir=os.path.dirname(os.path.abspath(path)))
