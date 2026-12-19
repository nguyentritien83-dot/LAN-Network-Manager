"""Soan noi dung tin nhan (chi text thuong, khong parse_mode). Lam sach ten thiet bi."""
from __future__ import annotations

import re
from typing import Any, Dict

_CTRL = re.compile(r"[\x00-\x1f\x7f]")
_IP = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


def clean(v: Any, n: int = 60) -> str:
    return _CTRL.sub(" ", str(v if v is not None else "")).strip()[:n]


def fmt_time(iso: Any) -> str:
    s = clean(iso, 40)
    return s.replace("T", " ")[:19] if s else "?"


def fmt_dur(sec: Any) -> str:
    try:
        s = int(sec)
    except (TypeError, ValueError):
        return "?"
    if s < 0:
        return "?"
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return " ".join(x for x in ("%d giờ" % h if h else "", "%d phút" % m if m else "", "%d giây" % s if (s or not (h or m)) else "") if x)


def event_key(ev: Dict[str, Any]) -> str:
    if ev.get("kind") == "DOWN":
        return "DOWN_OPEN" if ev.get("op") == "OPEN" else "DOWN_CLOSE"
    return "%s_%s" % (clean(ev.get("kind"), 20), clean(ev.get("op"), 8))


def format_event(ev: Dict[str, Any], label: str = "", suppressed: int = 0) -> str:
    name, ip = clean(ev.get("target_name")), clean(ev.get("ip"), 15)
    ip = ip if _IP.match(ip) else "?"
    head = ("[%s] " % clean(label, 40)) if label else ""
    if event_key(ev) == "DOWN_OPEN":
        txt = "%s🔴 MẤT KẾT NỐI\nThiết bị: %s (%s)\nGiờ mất: %s\nPhát hiện lúc: %s" % (head, name, ip, fmt_time(ev.get("started_at")), fmt_time(ev.get("detected_at")))
    else:
        txt = "%s✅ ĐÃ CÓ LẠI KẾT NỐI\nThiết bị: %s (%s)\nGiờ có lại: %s\nThời gian mất: %s" % (head, name, ip, fmt_time(ev.get("ended_at")), fmt_dur(ev.get("duration_s")))
    if suppressed:
        txt += "\n(Đã lược %d thông báo do giới hạn tần suất.)" % suppressed
    return txt


def format_test(label: str = "") -> str:
    return "%s🔔 Tin thử từ LAN Network Manager. Nếu anh/chị nhận được tin này thì kênh cảnh báo hoạt động." % (("[%s] " % clean(label, 40)) if label else "")
