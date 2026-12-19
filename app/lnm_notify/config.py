"""Cau hinh thong bao: <data>/notify/notify.json (KHONG chua token). Mac dinh enabled=false."""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

SENSITIVE = ("token", "password", "passwd", "secret", "key", "authorization", "api_hash", "community")
ALLOWED_EVENTS = ("DOWN_OPEN", "DOWN_CLOSE")                 # B8.4: chi mat ket noi + co lai (HIGH_LATENCY chua gui theo chi dinh)
DEFAULTS = {"enabled": False, "channel": "telegram", "chat_id": "", "events": list(ALLOWED_EVENTS), "label": "", "timeout_s": 8,
            "max_per_minute": 10}
_CHAT = re.compile(r"^-?\d{1,20}$")
TOKEN_RE = re.compile(r"^\d{6,12}:[A-Za-z0-9_-]{30,60}$")


class NotifyConfigError(Exception):
    pass


def notify_dir(data_dir: str) -> str:
    return os.path.join(data_dir, "notify")


def config_path(data_dir: str) -> str:
    return os.path.join(notify_dir(data_dir), "notify.json")


def _clean_label(v: Any) -> str:
    s = re.sub(r"[\x00-\x1f\x7f]", " ", str(v or ""))
    return s.strip()[:40]


def parse_config(d: Any) -> Dict[str, Any]:
    if not isinstance(d, dict):
        raise NotifyConfigError("Cau hinh phai la doi tuong JSON.")
    for k in d:
        if any(w in str(k).lower() for w in SENSITIVE):
            raise NotifyConfigError("Tu choi truong nhay cam '%s' trong cau hinh (token chi luu bang DPAPI)." % k)
    unknown = set(d) - set(DEFAULTS)
    if unknown:
        raise NotifyConfigError("Truong khong hop le: %s" % ", ".join(sorted(map(str, unknown))))
    c = dict(DEFAULTS)
    c.update(d)
    if not isinstance(c["enabled"], bool):
        raise NotifyConfigError("enabled phai la true/false.")
    if c["channel"] != "telegram":
        raise NotifyConfigError("Chi ho tro channel=telegram.")
    c["chat_id"] = str(c["chat_id"]).strip()
    if c["chat_id"] and not _CHAT.match(c["chat_id"]):
        raise NotifyConfigError("chat_id phai la so (nhom co the am).")
    ev = c["events"]
    if not isinstance(ev, list) or not ev or any(e not in ALLOWED_EVENTS for e in ev):
        raise NotifyConfigError("events chi gom: %s" % ", ".join(ALLOWED_EVENTS))
    c["events"] = sorted(set(ev))
    c["label"] = _clean_label(c["label"])
    for k, lo, hi in (("timeout_s", 2, 30), ("max_per_minute", 1, 30)):
        if not isinstance(c[k], int) or isinstance(c[k], bool) or not (lo <= c[k] <= hi):
            raise NotifyConfigError("%s phai la so nguyen %d-%d." % (k, lo, hi))
    if c["enabled"] and not c["chat_id"]:
        raise NotifyConfigError("Bat thong bao can chat_id.")
    return c


def load_config(data_dir: str) -> Optional[Dict[str, Any]]:
    p = config_path(data_dir)
    if not os.path.isfile(p):
        return None
    with open(p, "r", encoding="utf-8") as f:
        return parse_config(json.load(f))


def write_config(data_dir: str, cfg: Dict[str, Any]) -> None:
    c = parse_config(cfg)
    os.makedirs(notify_dir(data_dir), exist_ok=True)
    p = config_path(data_dir)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def mask_chat(chat_id: str) -> str:
    return ("***" + chat_id[-3:]) if len(chat_id) > 3 else ("***" if chat_id else "")
