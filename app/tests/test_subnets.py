"""Kiem thu B2: chinh sach subnet, CIDR, IP loai tru, gioi han 1024, kho subnet."""
import ipaddress
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm.modules.subnets import subnets as S                      # noqa: E402
from lnm.storage.json_store import JsonStore                      # noqa: E402

FIX = os.path.join(ROOT, "fixtures", "discovery_subnets.json")
CASES = json.load(open(FIX, encoding="utf-8"))["cases"]


def _full_check(cidr):
    net = S.parse_cidr(cidr)
    S.check_host_limit(net, (), 1024)
    return net


class TestCidrPolicy:
    @pytest.mark.parametrize("case", CASES, ids=[c["cidr"] or "<rong>" for c in CASES])
    def test_bang_ca_kiem_thu_tu_tep_mau(self, case):
        if case["valid"]:
            assert str(_full_check(case["cidr"])) == case["cidr"]
        else:
            with pytest.raises(S.SubnetPolicyError) as e:
                _full_check(case["cidr"])
            assert case["error_contains"].lower() in str(e.value).lower()

    def test_khong_chap_nhan_kieu_khac_chuoi(self):
        for bad in (None, 5, b"10.0.0.0/24", ["10.0.0.0/24"]):
            with pytest.raises(S.SubnetPolicyError):
                S.parse_cidr(bad)

    def test_khoang_trang_hai_dau_duoc_cat(self):
        assert str(S.parse_cidr("  10.99.0.0/24 ")) == "10.99.0.0/24"

    def test_khoang_trang_giua_bi_tu_choi(self):
        with pytest.raises(S.SubnetPolicyError):
            S.parse_cidr("10.99.0. 0/24")

    def test_thong_bao_bit_may_chu_goi_y_dang_dung(self):
        with pytest.raises(S.SubnetPolicyError) as e:
            S.parse_cidr("10.99.0.5/24")
        assert "10.99.0.0/24" in str(e.value)

    def test_ba_khoi_rieng_dung_bien(self):
        assert str(S.parse_cidr("172.16.0.0/24")) == "172.16.0.0/24"
        assert str(S.parse_cidr("172.31.255.0/24")) == "172.31.255.0/24"
        for bad in ("172.15.255.0/24", "172.32.0.0/24", "192.167.0.0/24", "192.169.0.0/24", "11.0.0.0/24"):
            with pytest.raises(S.SubnetPolicyError):
                S.parse_cidr(bad)

    def test_ipv6_bi_tu_choi_ro_rang(self):
        for bad in ("::1/128", "fe80::/64", "2001:db8::/32", "10.0.0.0/24:x"):
            with pytest.raises(S.SubnetPolicyError):
                S.parse_cidr(bad)


class TestExclusionsAndLimit:
    NET = ipaddress.IPv4Network("10.99.0.0/24")

    def test_loai_tru_hop_le_duoc_sap_xep_va_gop_trung(self):
        assert S.parse_exclusions(self.NET, ["10.99.0.9", "10.99.0.1", "10.99.0.9"]) == ("10.99.0.1", "10.99.0.9")

    @pytest.mark.parametrize("bad", ["10.99.1.5", "10.99.0.0", "10.99.0.255", "abc", "10.99.0.01", "::1", 5, None])
    def test_loai_tru_ngoai_dai_host_hoac_sai_bi_tu_choi_ca_thao_tac(self, bad):
        with pytest.raises(S.SubnetPolicyError):
            S.parse_exclusions(self.NET, ["10.99.0.7", bad])

    def test_danh_sach_loai_tru_sai_kieu(self):
        for bad in ("10.99.0.7", b"x", 5, {"a": 1}):
            with pytest.raises(S.SubnetPolicyError):
                S.parse_exclusions(self.NET, bad)

    def test_gioi_han_tinh_theo_host_thuc_te_sau_loai_tru(self):
        net = ipaddress.IPv4Network("10.99.0.0/22")     # 1022 host
        assert S.effective_host_count(net, ()) == 1022
        S.check_host_limit(net, (), 1024)
        net21 = ipaddress.IPv4Network("10.99.0.0/21")   # 2046 host
        with pytest.raises(S.SubnetPolicyError):
            S.check_host_limit(net21, (), 1024)
        excl = [str(h) for h in list(net21.hosts())[:1022]]
        assert S.check_host_limit(net21, excl, 1024) == 1024     # sau khi tru dung 1024 IP => cho phep

    def test_ranh_gioi_1024_va_1025(self):
        net21 = ipaddress.IPv4Network("10.99.0.0/21")
        e1 = [str(h) for h in list(net21.hosts())[:1022]]
        e2 = e1[:-1]
        assert S.check_host_limit(net21, e1, 1024) == 1024
        with pytest.raises(S.SubnetPolicyError):
            S.check_host_limit(net21, e2, 1024)          # con 1025

    def test_dai_lon_bi_tu_choi_bang_so_hoc_khong_liet_ke(self):
        net = ipaddress.IPv4Network("10.0.0.0/8")
        with pytest.raises(S.SubnetPolicyError):
            S.host_ips(net, (), 1024)

    def test_host_ips_bo_dia_chi_mang_broadcast_va_loai_tru(self):
        net = ipaddress.IPv4Network("10.99.0.0/29")
        assert S.host_ips(net, ("10.99.0.3",), 1024) == ["10.99.0.1", "10.99.0.2", "10.99.0.4", "10.99.0.5", "10.99.0.6"]

    def test_prefix_30_co_2_host(self):
        assert S.host_ips(ipaddress.IPv4Network("10.99.0.0/30"), (), 1024) == ["10.99.0.1", "10.99.0.2"]


class TestRegistry:
    def _reg(self, tmp_path, max_hosts=1024):
        return S.SubnetRegistry(JsonStore(str(tmp_path)), max_hosts=max_hosts)

    def test_them_liet_ke_lay_xoa(self, tmp_path):
        r = self._reg(tmp_path)
        s = r.add("10.99.0.0/24", "Khu A", ["10.99.0.1"])
        assert s.subnet_id == "10_99_0_0_24" and s.exclusions == ("10.99.0.1",)
        assert [x.cidr for x in r.list()] == ["10.99.0.0/24"]
        assert r.get("10_99_0_0_24").name == "Khu A"
        assert "10.99.0.1" not in r.scan_ips("10_99_0_0_24") and len(r.scan_ips("10_99_0_0_24")) == 253
        r.remove("10_99_0_0_24")
        assert r.list() == []
        with pytest.raises(S.SubnetPolicyError):
            r.remove("10_99_0_0_24")

    def test_trung_cidr_khac_ten_bi_tu_choi(self, tmp_path):
        r = self._reg(tmp_path)
        r.add("10.99.0.0/24", "Khu A")
        with pytest.raises(S.SubnetPolicyError) as e:
            r.add("10.99.0.0/24", "Ten khac")
        assert "da ton tai" in str(e.value)
        assert len(r.list()) == 1

    def test_trung_ten_khac_cidr_bi_tu_choi_khong_phan_biet_hoa_thuong(self, tmp_path):
        r = self._reg(tmp_path)
        r.add("10.99.0.0/24", "Khu A")
        with pytest.raises(S.SubnetPolicyError):
            r.add("10.98.0.0/24", "khu a")

    def test_chong_lan_bi_tu_choi_ca_hai_chieu(self, tmp_path):
        r = self._reg(tmp_path)
        r.add("10.99.0.0/22", "Rong")
        with pytest.raises(S.SubnetPolicyError):
            r.add("10.99.1.0/24", "Con trong")
        r2 = self._reg(tmp_path / "x")
        r2.add("10.99.1.0/24", "Con")
        with pytest.raises(S.SubnetPolicyError):
            r2.add("10.99.0.0/22", "Cha")

    def test_cac_dai_ke_nhau_khong_chong_lan(self, tmp_path):
        r = self._reg(tmp_path)
        r.add("10.99.0.0/24", "A")
        r.add("10.99.1.0/24", "B")
        assert len(r.list()) == 2

    def test_vuot_gioi_han_khi_them(self, tmp_path):
        r = self._reg(tmp_path, max_hosts=100)
        with pytest.raises(S.SubnetPolicyError):
            r.add("10.99.0.0/24", "Qua lon")
        assert r.add("10.99.0.0/24", "Du nho", [str(h) for h in list(ipaddress.IPv4Network("10.99.0.0/24").hosts())[:154]])

    def test_loai_tru_ngoai_dai_tu_choi_va_khong_luu(self, tmp_path):
        r = self._reg(tmp_path)
        with pytest.raises(S.SubnetPolicyError):
            r.add("10.99.0.0/24", "A", ["10.99.5.5"])
        assert r.list() == []

    def test_cap_nhat_loai_tru(self, tmp_path):
        r = self._reg(tmp_path)
        r.add("10.99.0.0/24", "A")
        r.set_exclusions("10_99_0_0_24", ["10.99.0.2"])
        assert r.get("10_99_0_0_24").exclusions == ("10.99.0.2",)
        with pytest.raises(S.SubnetPolicyError):
            r.set_exclusions("10_99_0_0_24", ["10.99.9.9"])
        assert r.get("10_99_0_0_24").exclusions == ("10.99.0.2",)

    def test_doi_ten(self, tmp_path):
        r = self._reg(tmp_path)
        r.add("10.99.0.0/24", "A")
        r.add("10.98.0.0/24", "B")
        assert r.rename("10_99_0_0_24", "A moi").name == "A moi"
        with pytest.raises(S.SubnetPolicyError):
            r.rename("10_99_0_0_24", "b")

    @pytest.mark.parametrize("name", ["", "   ", "x" * 65, "co\nxuong", "co\x00null", 5, None])
    def test_ten_khong_hop_le(self, tmp_path, name):
        with pytest.raises(S.SubnetPolicyError):
            self._reg(tmp_path).add("10.99.0.0/24", name)

    def test_kho_subnet_hong_bao_loi_khong_nuot(self, tmp_path):
        r = self._reg(tmp_path)
        r.add("10.99.0.0/24", "A")
        (tmp_path / "subnets.json").write_text("{hong", encoding="utf-8")
        with pytest.raises(S.SubnetPolicyError):
            r.list()

    def test_ban_ghi_subnet_bi_sua_sai_bi_phat_hien(self, tmp_path):
        r = self._reg(tmp_path)
        r.add("10.99.0.0/24", "A")
        path = tmp_path / "subnets.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data[0]["cidr"] = "8.8.8.0/24"
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(S.SubnetPolicyError):
            r.list()

    def test_khong_luu_truong_nhay_cam(self, tmp_path):
        r = self._reg(tmp_path)
        r.add("10.99.0.0/24", "A")
        text = (tmp_path / "subnets.json").read_text(encoding="utf-8").lower()
        for w in ("password", "secret", "token", "community"):
            assert w not in text

    def test_max_hosts_khong_hop_le(self, tmp_path):
        for bad in (0, -1, True, "5"):
            with pytest.raises(S.SubnetPolicyError):
                S.SubnetRegistry(JsonStore(str(tmp_path)), max_hosts=bad)
