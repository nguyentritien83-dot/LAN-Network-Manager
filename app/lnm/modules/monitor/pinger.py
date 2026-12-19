"""Phan THUAN cua ping: kiem tra dia chi, dung lenh, doc ket qua. KHONG chay lenh (viec do o lnm_ui/pinger.py,
ngoai goi lnm/ de giu cach ly B1). Thanh cong = ma thoat 0 VA co 'TTL=' (Windows tra ma 0 ca khi 'Destination host unreachable').
RTT lay tu 'time=12ms' / 'time<1ms' / 'time=0.5 ms' (don vi 'ms' khong doi theo ngon ngu he dieu hanh)."""
import ipaddress
import math
import re
from typing import Any, Dict, Optional

_RTT = re.compile(r"([=<])\s*(\d+(?:[.,]\d+)?)\s*ms", re.I)
_TTL = re.compile(r"\bttl\s*=", re.I)
_DOTTED = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


def validate_ip(ip: Any) -> str:
    """Chi IPv4 RFC1918 hoac loopback. Tu choi: IP cong cong, multicast, 0.0.0.0, chuoi la, so 0 dau, khoang trang."""
    if not isinstance(ip, str) or not _DOTTED.match(ip):
        raise ValueError("Dia chi IP khong hop le (chi nhan IPv4 dang a.b.c.d).")
    if any(len(x) > 1 and x.startswith("0") for x in ip.split(".")):
        raise ValueError("Dia chi IP khong hop le (khong dung so 0 o dau).")
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        raise ValueError("Dia chi IP khong hop le.")
    if not (a.is_loopback or any(a in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))):
        raise ValueError("Chi cho phep dia chi mang noi bo (10.x, 172.16-31.x, 192.168.x) hoac 127.x.")
    return str(a)


def build_command(ip: str, timeout_ms: int, os_name: str) -> list:
    if os_name == "nt":
        return ["ping", "-n", "1", "-w", str(int(timeout_ms)), ip]
    return ["ping", "-c", "1", "-W", str(max(1, int(math.ceil(timeout_ms / 1000.0)))), ip]


def parse_rtt(text: str) -> Optional[float]:
    m = _RTT.search(text or "")
    if not m:
        return None
    v = float(m.group(2).replace(",", "."))
    return round(v / 2.0, 3) if m.group(1) == "<" else v        # 'time<1ms' -> 0.5 ms


def classify_output(returncode: int, text: str) -> Dict[str, Any]:
    """Thanh cong = ma thoat 0 VA co 'TTL='. Khong co: that bai (NO_REPLY). HAM THUAN."""
    if returncode == 0 and _TTL.search(text or ""):
        return {"ok": True, "rtt_ms": parse_rtt(text), "error": None}
    return {"ok": False, "rtt_ms": None, "error": "NO_REPLY"}
