import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import b7_6_hosts_probe as P                    # noqa: E402
import b7_classify_pytest as C                  # noqa: E402


def test_verdict_probe():
    ok, lost = {"status": 400, "server_got": True}, {"status": None, "server_got": False}
    assert P.verdict([lost], [ok]) == "CAT_TRUOC_KHI_TOI_UNG_DUNG"
    assert P.verdict([ok], [ok]) == "KHONG_TAI_HIEN"
    assert P.verdict([{"status": None, "server_got": True}], [ok]).startswith("CAN_DIEU_TRA")
    assert P.verdict([{"status": 200, "server_got": True}], [ok]).startswith("FAIL")
    assert P.verdict([lost], [lost]).startswith("INCONCLUSIVE")


def test_hosts_phan_hoi_rong_can_xac_minh():
    with open(os.path.join(ROOT, "tests", "data_b7_5", "pytest_win314_b7_3_excerpt.txt"), encoding="utf-8") as f:
        r = C.classify(f.read())
    assert r["classified"]["needs_verification"] == [C.KNOWN_ENV[3]] and r["verdict"] != "PASS"
