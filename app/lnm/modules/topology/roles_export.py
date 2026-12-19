"""Xuat vai tro cong tu topology sang dinh dang cua Link Speed (B2b) - CHI DOC, khong sua B2b.
Chi cac vai tro da CONFIRMED moi duoc xuat ('access'/'trunk'/'uplink'/'lag'); con lai 'unknown' (B2b se Unknown, an toan).
"""
from __future__ import annotations

from typing import Any, Dict, List


def linkspeed_roles(topology: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for p in topology["ports"]:
        ok = p["role_status"] == "CONFIRMED" and p["role"] != "UNKNOWN"
        out.append({"switch_id": p["switch_id"], "ifindex": p["ifindex"], "role": p["role"].lower() if ok else "unknown"})
    return out
