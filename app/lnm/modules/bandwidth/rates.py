"""Tinh toc do (bit/s) tu hai lan doc bo dem byte cua cong (ifInOctets/ifOutOctets, hoac ifHC*). HAM THUAN.

Huong: tren cong access cua switch, `in` = switch NHAN tu thiet bi (thiet bi TAI LEN/upload);
`out` = switch GUI cho thiet bi (thiet bi TAI XUONG/download).
Bao thu: khong doan khi du lieu khong dang tin: bo dem giam (reset), tran 32-bit khong kiem chung duoc, toc do vuot qua
toc do lien ket, khoang thoi gian khong hop le -> tra None kem ly do (khong bao gio tra so lieu bia).
Tham so khoang thoi gian la TAM (PROVISIONAL): chua co gia tri duoc duyet.
"""
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional

WRAP32 = 2 ** 32


@dataclass(frozen=True)
class BandwidthParams:
    min_interval_s: float = 5.0          # PROVISIONAL
    max_interval_s: float = 900.0        # PROVISIONAL
    plausible_factor: float = 1.05       # toc do do duoc > toc do lien ket * he so nay -> khong hop ly


def _is_counter(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def direction_rate(prev: Any, cur: Any, bits: int, interval_s: float, speed_mbps: Optional[int], params: BandwidthParams) -> Dict[str, Any]:
    if not (_is_counter(prev) and _is_counter(cur)):
        return {"bps": None, "reason": "COUNTER_INVALID", "wrapped": False}
    wrapped = False
    if cur >= prev:
        delta = cur - prev
    elif bits == 32 and prev < WRAP32 and cur < WRAP32:
        if not speed_mbps:
            return {"bps": None, "reason": "SPEED_UNKNOWN_CANNOT_VALIDATE_WRAP", "wrapped": False}
        delta, wrapped = cur + WRAP32 - prev, True      # gia dinh dung MOT lan tran; duoc kiem tra hop ly ben duoi
    else:
        return {"bps": None, "reason": "COUNTER_RESET", "wrapped": False}
    bps = delta * 8.0 / interval_s
    if speed_mbps and bps > speed_mbps * 1e6 * params.plausible_factor:
        return {"bps": None, "reason": "RATE_EXCEEDS_LINK_SPEED", "wrapped": wrapped}
    return {"bps": bps, "reason": None, "wrapped": wrapped}


def port_rate(prev: Mapping[str, Any], cur: Mapping[str, Any], interval_s: float, params: BandwidthParams) -> Dict[str, Any]:
    """prev/cur: {"in_octets","out_octets","counter_bits","speed_mbps","oper_status"}."""
    out: Dict[str, Any] = {"in_bps": None, "out_bps": None, "in_util_pct": None, "out_util_pct": None, "in_reason": None,
                           "out_reason": None, "wrapped": False, "interval_s": interval_s, "status": "INVALID"}
    if interval_s <= 0:
        reason = "NON_POSITIVE_INTERVAL"
    elif interval_s < params.min_interval_s:
        reason = "INTERVAL_TOO_SHORT"
    elif interval_s > params.max_interval_s:
        reason = "INTERVAL_TOO_LONG"
    elif prev.get("counter_bits") != cur.get("counter_bits") or cur.get("counter_bits") not in (32, 64):
        reason = "COUNTER_WIDTH_INVALID_OR_CHANGED"
    else:
        reason = None
    if reason:
        out["in_reason"] = out["out_reason"] = reason
        return out
    speed = cur.get("speed_mbps") if isinstance(cur.get("speed_mbps"), int) and cur.get("speed_mbps") > 0 else None
    bits = cur["counter_bits"]
    for d, key in (("in", "in_octets"), ("out", "out_octets")):
        r = direction_rate(prev.get(key), cur.get(key), bits, interval_s, speed, params)
        out[d + "_bps"], out[d + "_reason"] = r["bps"], r["reason"]
        out["wrapped"] = out["wrapped"] or r["wrapped"]
        if r["bps"] is not None and speed:
            out[d + "_util_pct"] = round(r["bps"] / (speed * 1e6) * 100.0, 2)
    ok = [out["in_bps"] is not None, out["out_bps"] is not None]
    if all(ok):
        out["status"] = "OK" if cur.get("oper_status") == "up" else "PORT_NOT_UP"
    elif any(ok):
        out["status"] = "PARTIAL"
    return out
