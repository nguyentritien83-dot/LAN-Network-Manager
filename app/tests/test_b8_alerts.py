"""B8: Alert Center (chi ghi nhan/hien thi). Muc do va nguong la TAM (PROVISIONAL)."""
import ast
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.alerts import center as A                               # noqa: E402
from lnm.modules.alerts import sources as SRC                            # noqa: E402

with open(os.path.join(ROOT, "fixtures", "b8", "alert_cases.json"), encoding="utf-8") as f:
    DATA = json.load(f)
TS = ["2026-12-01T08:00:00+07:00", "2026-12-01T09:00:00+07:00", "2026-12-01T10:00:00+07:00", "2026-12-01T11:00:00+07:00"]


@pytest.mark.parametrize("case", DATA["connectivity"], ids=lambda c: c["id"])
def test_phan_biet_thieu_bang_chung_va_mat_ket_noi(case):
    assert A.classify_connectivity(case["hist"], case["seen"], case["sw_ok"], DATA["provisional_threshold"]) == case["exp"]


def test_nguong_bat_buoc_va_khong_tu_dat():
    for bad in (None, 0, True):
        with pytest.raises(A.AlertError):
            A.classify_connectivity([], True, True, bad)


def test_vong_doi_va_chuyen_trang_thai_hop_le():
    c = A.AlertCenter()
    aid, dup = c.raise_alert("IP_CONFLICT", "s|192.0.2.10", "discovery", [{"k": 1}], TS[0])
    assert not dup and c.get(aid)["status"] == "NEW"
    with pytest.raises(A.AlertError):
        c.resolve(aid, TS[1])                      # NEW -> RESOLVED khong hop le
    c.acknowledge(aid, TS[1]); c.resolve(aid, TS[2])
    assert c.get(aid)["status"] == "RESOLVED"
    with pytest.raises(A.AlertError):
        c.acknowledge(aid, TS[3])                  # RESOLVED la cuoi


def test_chong_trung_va_tai_phat_sau_resolved():
    c = A.AlertCenter()
    a1, _ = c.raise_alert("IP_CONFLICT", "x", "d", [{"k": 1}], TS[0])
    a2, d2 = c.raise_alert("IP_CONFLICT", "x", "d", [{"k": 2}], TS[1])
    assert a1 == a2 and d2 and c.get(a1)["occurrences"] == 2 and len(c.list()) == 1
    c.acknowledge(a1, TS[2])
    a3, d3 = c.raise_alert("IP_CONFLICT", "x", "d", [{"k": 3}], TS[2])      # dang ACKNOWLEDGED van la mo
    assert a3 == a1 and d3
    c.resolve(a1, TS[3])
    a4, d4 = c.raise_alert("IP_CONFLICT", "x", "d", [{"k": 4}], TS[3])
    assert a4 != a1 and not d4


def test_bang_chung_va_loai_hop_le_la_bat_buoc():
    c = A.AlertCenter()
    with pytest.raises(A.AlertError):
        c.raise_alert("IP_CONFLICT", "x", "d", [], TS[0])
    with pytest.raises(A.AlertError):
        c.raise_alert("DISABLE_PORT", "x", "d", [{"k": 1}], TS[0])


def test_che_bi_mat_trong_bang_chung_va_ban_sao_doc_lap():
    fake = "FAKE-NOT-A-SECRET-123"
    c = A.AlertCenter()
    aid, _ = c.raise_alert("EVIDENCE_INSUFFICIENT", "sw", "t",
                           [{"community": fake, "nested": {"password": fake, "port": "GE1"}, "l": [{"api_key": fake}]}], TS[0])
    dumped = json.dumps(c.get(aid))
    assert fake not in dumped and "GE1" in dumped
    c.get(aid)["status"] = "RESOLVED"                  # get() tra ban sao: khong doi duoc trang thai
    assert c.get(aid)["status"] == "NEW"


def test_luu_va_nap_lai_giu_nguyen():
    c = A.AlertCenter()
    a, _ = c.raise_alert("MAC_MOVE", "m", "t", [{"k": 1}], TS[0]); c.acknowledge(a, TS[1])
    d = json.loads(json.dumps(c.to_dict()))
    c2 = A.AlertCenter.from_dict(d)
    assert c2.get(a)["status"] == "ACKNOWLEDGED"
    assert c2.raise_alert("MAC_MOVE", "m2", "t", [{"k": 1}], TS[2])[0] != a
    with pytest.raises(A.AlertError):
        A.AlertCenter.from_dict({"seq": 1, "alerts": [{"id": "x", "status": "BOGUS", "type": "MAC_MOVE"}]})


def test_moi_canh_bao_danh_dau_tam():
    c = A.AlertCenter()
    a, _ = c.raise_alert("LOOP_CONFIRMED", "sw", "t", [{"k": 1}], TS[0])
    assert c.get(a)["provisional"] is True


def test_loop_not_evaluated_khong_sinh_canh_bao_loop():
    c = A.AlertCenter()
    ids = SRC.from_topology(c, {"conflicts": [], "data_gaps": [], "loop_assessment": {"state": "NOT_EVALUATED"}}, "sn", TS[0])
    assert ids == [] and c.list() == []
    ids = SRC.from_topology(c, {"loop_assessment": {"state": "LOOP_CONFIRMED"}}, "sn", TS[1])
    assert [c.get(i)["type"] for i in ids] == ["LOOP_CONFIRMED"]


def test_thieu_du_lieu_la_evidence_insufficient_khong_phai_mat_ket_noi():
    c = A.AlertCenter()
    ids = SRC.from_topology(c, {"data_gaps": [{"switch_id": "sw-2", "source": "LLDP", "reason": "NOT_READ", "detail": "d"}]}, "sn", TS[0])
    assert [c.get(i)["type"] for i in ids] == ["EVIDENCE_INSUFFICIENT"]


def test_ip_conflict_tu_dong_discovery_va_khong_chon_mac_chinh():
    c = A.AlertCenter()
    rows = [{"ip": "10.99.0.9", "conflict": True, "macs": ["b", "a"], "status": "ACTIVE", "flags": []},
            {"ip": "10.99.0.10", "conflict": False, "macs": ["a"], "status": "ACTIVE", "flags": []}]
    ids = SRC.from_discovery_rows(c, rows, "sn", TS[0])
    assert len(ids) == 1
    ev = c.get(ids[0])["evidence"][0]
    assert ev["macs"] == ["a", "b"] and "mac" not in ev


def test_canh_bao_tu_su_kien_mac_va_dedup():
    c = A.AlertCenter()
    e = {"type": "MAC_MOVE", "mac": "m1", "from": "GE4", "to": "GE6", "ts": TS[0]}
    i1 = SRC.from_mac_events(c, [e], TS[0]); i2 = SRC.from_mac_events(c, [e], TS[1])
    assert i1 == i2 and c.get(i1[0])["occurrences"] == 2


# ---- chinh sach tinh: chi hien thi, khong tac dong thiet bi
FORBIDDEN_IMPORTS = {"socket", "subprocess", "os", "sys", "requests", "urllib", "http", "ftplib", "telnetlib", "smtplib",
                     "pysnmp", "paramiko", "ctypes", "shutil", "sqlite3", "winreg"}
FORBIDDEN_NAME_PARTS = ("shutdown", "disable", "stp", "reboot", "write_config", "set_port", "execute", "run_command")


def _mods():
    base = os.path.join(ROOT, "lnm", "modules", "alerts")
    return [os.path.join(base, n) for n in ("center.py", "sources.py")] + [os.path.join(ROOT, "lnm", "modules", "topology", "mac_events.py")]


def _imports(path):
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            out.add(n.module.split(".")[0])
    return out


def test_module_canh_bao_khong_nhap_thu_vien_mang_hay_he_thong():
    for m in _mods():
        assert not (_imports(m) & FORBIDDEN_IMPORTS), (m, _imports(m))


def test_api_cong_khai_chi_la_ghi_nhan_va_hien_thi():
    public = {n for n in dir(A.AlertCenter) if not n.startswith("_")}
    assert public == {"raise_alert", "acknowledge", "resolve", "get", "list", "to_dict", "from_dict"}
    for m in _mods():
        with open(m, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.FunctionDef):
                assert not any(p in n.name.lower() for p in FORBIDDEN_NAME_PARTS), (m, n.name)
