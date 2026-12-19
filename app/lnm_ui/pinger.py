"""B8.2: chay lenh `ping` (1 goi) toi mot thiet bi DO NGUOI DUNG CHON. Nam trong lnm_ui/ (cung nhom voi lanview/speed) de goi lnm/ giu cach ly.
LENH CO DINH, danh sach doi so, KHONG shell; dia chi da kiem tra (chi mang noi bo/loopback). Khong quet, khong SNMP, chi doc."""
import os
import subprocess
from typing import Any, Callable, Dict, Optional

from lnm.modules.monitor import pinger as P


def ping_once(ip: str, timeout_ms: int = 2000, runner: Callable[..., Any] = subprocess.run, os_name: Optional[str] = None) -> Dict[str, Any]:
    """Tra {ok, rtt_ms, error}. error='TOOL_ERROR' = khong chay duoc lenh ping (KHONG tinh la mat ket noi)."""
    ip = P.validate_ip(ip)
    name = os_name or os.name
    kw: Dict[str, Any] = {"capture_output": True, "timeout": timeout_ms / 1000.0 + 3.0}
    if name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = runner(P.build_command(ip, timeout_ms, name), **kw)
    except subprocess.TimeoutExpired:
        return {"ok": False, "rtt_ms": None, "error": "TIMEOUT"}
    except (OSError, ValueError):
        return {"ok": False, "rtt_ms": None, "error": "TOOL_ERROR"}
    text = r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, (bytes, bytearray)) else str(r.stdout or "")
    return P.classify_output(r.returncode, text)
