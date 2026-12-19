"""B8: LLDP ba trang thai trong Link Speed. UNKNOWN (thieu/null/khong doc duoc) KHONG BAO GIO la NO_NEIGHBOR."""
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.linkspeed import attribution as AT                      # noqa: E402
from lnm.modules.linkspeed.adapters import parse_source                  # noqa: E402
from lnm.modules.linkspeed.models import LinkSpeedParams, Reason         # noqa: E402

TZ = timezone(timedelta(hours=7))
NOW = datetime(2026, 12, 12, 13, 40, tzinfo=TZ)
MA = "02:00:00:00:00:0a"
P = LinkSpeedParams()


def port(**over):
    d = {"ifindex": 1, "name": "Gi1/0/1", "oper_status": "up", "if_speed_bps": 1_000_000_000,
         "if_high_speed_mbps": 1000, "role": "access", "lldp_neighbor": False, "macs": [MA]}
    d.update(over)
    return d


def attribute(p):
    data = {"switches": [{"switch_id": "sw1", "name": "SW1", "observed_at": (NOW - timedelta(minutes=2)).isoformat(),
                          "mac_table_ok": True, "ports": [p]}], "agents": [], "intermediate_macs": []}
    s = parse_source(data)
    if s.problems:
        return s.problems, None
    return [], AT.attribute("10.99.0.10", [MA], [], s.switches, s.agents, s.intermediate_macs, P)


def test_lldp_doc_duoc_va_khong_co_neighbor_thi_gan_toc_do():
    pr, row = attribute(port(lldp_neighbor=False))
    assert not pr and row["speed_mbps"] == 1000 and row["group"] == "1000"


def test_lldp_thieu_khoa_la_unknown_khong_gan_toc_do():
    p = port()
    del p["lldp_neighbor"]
    pr, row = attribute(p)
    assert not pr and row["speed_mbps"] is None and row["group"] == "UNKNOWN"
    assert row["unknown_reason"] == Reason.LLDP_UNKNOWN.value


def test_lldp_null_la_unknown():
    pr, row = attribute(port(lldp_neighbor=None))
    assert not pr and row["speed_mbps"] is None and row["unknown_reason"] == "LLDP_UNKNOWN"


def test_lldp_co_neighbor_la_thiet_bi_trung_gian():
    pr, row = attribute(port(lldp_neighbor=True))
    assert not pr and row["speed_mbps"] is None and row["unknown_reason"] == "INTERMEDIATE_DEVICE"


@pytest.mark.parametrize("bad", ["no", 0, 1, [], {}])
def test_lldp_kieu_sai_bi_tu_choi(bad):
    pr, row = attribute(port(lldp_neighbor=bad))
    assert pr and row is None


def test_thieu_khoa_khac_voi_false_tuong_minh():
    explicit = port(lldp_neighbor=False)
    missing = port()
    del missing["lldp_neighbor"]
    _, r1 = attribute(explicit)
    _, r2 = attribute(missing)
    assert r1["speed_mbps"] == 1000 and r2["speed_mbps"] is None     # cung du lieu, chi khac viec LLDP da doc hay chua


def test_ly_do_moi_co_nhan_tren_giao_dien():
    from lnm_ui import views
    src = open(os.path.join(ROOT, "lnm_ui", "views.py"), encoding="utf-8").read()
    assert '"LLDP_UNKNOWN"' in src and views is not None
