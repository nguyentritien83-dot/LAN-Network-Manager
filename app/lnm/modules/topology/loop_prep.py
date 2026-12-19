"""Chuan bi du lieu cho phat hien loop sau nay (B3). CHI phan loai tin hieu, KHONG canh bao, KHONG duoc topology goi tu dong.

 - Tin hieu CAU TRUC/YEU (khong bao gio tu no tao ket luan loop): MAC_ON_MULTIPLE_PORTS, MANY_MACS_ON_PORT, LLDP_MAC_CONFLICT,
   INCOMPLETE_TOPOLOGY, REDUNDANT_PHYSICAL_PATH (chi la dieu kien CAN).
 - Tin hieu DONG/MANH: MAC_FLAP_TIME_SERIES, BROADCAST_STORM, STP_TOPOLOGY_CHANGES.
 - LOOP_CANDIDATE: co it nhat 1 tin hieu manh (can kiem tra).
 - LOOP_CONFIRMED: >=2 LOAI tin hieu manh doc lap, cung co REDUNDANT_PHYSICAL_PATH, moi tin hieu manh con tuoi (khong stale) va
   khong duoc giai thich boi nhom cong do quan tri vien khai bao (explained_by_admin_group).
 - Khong co tin hieu manh -> state None (KHONG ket luan loop).
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

from lnm.modules.topology.models import TopologyError

WEAK = frozenset({"MAC_ON_MULTIPLE_PORTS", "MANY_MACS_ON_PORT", "LLDP_MAC_CONFLICT", "INCOMPLETE_TOPOLOGY", "REDUNDANT_PHYSICAL_PATH"})
STRONG = frozenset({"MAC_FLAP_TIME_SERIES", "BROADCAST_STORM", "STP_TOPOLOGY_CHANGES"})
LOOP_CANDIDATE = "LOOP_CANDIDATE"
LOOP_CONFIRMED = "LOOP_CONFIRMED"


def classify_loop_signals(signals: Iterable[Any]) -> Dict[str, Any]:
    kinds_strong, kinds_weak, ignored = set(), set(), []
    stale_strong = set()
    for s in signals:
        if not isinstance(s, dict) or s.get("kind") not in WEAK | STRONG:
            raise TopologyError("tin hieu loop khong hop le")
        k = s["kind"]
        if k in STRONG:
            if s.get("explained_by_admin_group") is True:
                ignored.append(k)
                continue
            if s.get("stale") is True:
                stale_strong.add(k)
                continue
            kinds_strong.add(k)
        else:
            kinds_weak.add(k)
    state: Optional[str] = None
    if kinds_strong:
        state = LOOP_CANDIDATE
        if len(kinds_strong) >= 2 and "REDUNDANT_PHYSICAL_PATH" in kinds_weak:
            state = LOOP_CONFIRMED
    return {"state": state, "strong_kinds": sorted(kinds_strong), "weak_kinds": sorted(kinds_weak),
            "ignored_explained": sorted(ignored), "stale_strong": sorted(stale_strong),
            "note": "Tin hieu yeu mot minh khong bao gio la loop; LOOP_CONFIRMED can >=2 loai tin hieu manh doc lap + duong vat ly du."}
