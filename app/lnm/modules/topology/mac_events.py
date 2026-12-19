"""B8: su kien MAC (MAC_MOVE, MAC_CONFLICT) tu cac lan chup bang MAC. HAM THUAN: khong I/O, khong mang.

Quy tac:
  - MAC doi cong giua hai lan chup -> MAC_MOVE; MAC xuat hien tren >= 2 cong trong cung mot lan chup -> MAC_CONFLICT.
  - Neu cac cong cung thuoc mot nhom cong do quan tri vien khai bao (vd. HIS GE21+GE22) thi su kien bi NEN
    (tra ve trong `suppressed`, khong phat canh bao). Nhom cong KHONG duoc coi la LAG/LACP.
  - Khong tu suy ra loop tu su kien MAC: day chi la du lieu dau vao cho loop_prep (tin hieu yeu/manh do loai cua no).
"""
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple


def _port_group_index(groups: Mapping[str, Iterable[str]]) -> Dict[str, str]:
    idx: Dict[str, str] = {}
    for name, ports in groups.items():
        for p in ports:
            if p in idx and idx[p] != name:
                raise ValueError("cong %r thuoc hai nhom khac nhau" % (p,))
            idx[p] = name
    return idx


def detect_mac_events(snapshots: Sequence[Mapping[str, Any]], groups: Mapping[str, Iterable[str]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """snapshots: [{"ts": str, "entries": [{"mac": str, "port": str}]}] theo thu tu thoi gian (cu -> moi).
    groups: {ten_nhom: [khoa cong, ...]}. Tra (events, suppressed)."""
    idx = _port_group_index(groups)

    def same_group(a: str, b: str) -> bool:
        return a in idx and idx.get(a) == idx.get(b)

    events: List[Dict[str, Any]] = []
    suppressed: List[Dict[str, Any]] = []
    for snap in snapshots:
        seen: Dict[str, set] = {}
        for e in snap["entries"]:
            seen.setdefault(e["mac"].lower(), set()).add(e["port"])
        for mac, ports in seen.items():
            if len(ports) >= 2:
                ps = sorted(ports)
                item = {"type": "MAC_CONFLICT", "mac": mac, "ports": ps, "ts": snap["ts"]}
                (suppressed if all(same_group(ps[0], q) for q in ps[1:]) else events).append(item)
    for prev, cur in zip(snapshots, snapshots[1:]):
        before = {e["mac"].lower(): e["port"] for e in prev["entries"]}
        for e in cur["entries"]:
            mac = e["mac"].lower()
            if mac in before and before[mac] != e["port"]:
                item = {"type": "MAC_MOVE", "mac": mac, "from": before[mac], "to": e["port"], "ts": cur["ts"]}
                (suppressed if same_group(before[mac], e["port"]) else events).append(item)
    return events, suppressed
