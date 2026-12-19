import pytest

from lnm_ui import speed as S


def test_doc_ket_qua():
    out = S.measure(lambda: '[{"name":"Ethernet","desc":"NIC","link_down":1000,"link_up":1000,"down":12.3456,"up":0}]')
    assert out["adapters"][0]["down"] == 12.35 and out["adapters"][0]["link_down"] == 1000.0


def test_ket_qua_hong_bao_loi():
    with pytest.raises(OSError):
        S.measure(lambda: "loi")


def test_chi_chay_lenh_co_dinh_chi_doc():
    src = open(S.__file__, encoding="utf-8").read()
    assert src.count("subprocess.run(") == 1 and '"-Command", PS]' in src
    assert not any(w in S.PS for w in ("Set-", "New-", "Remove-", "Restart-", "Disable-", "Enable-", "Invoke-", "Net.WebClient"))
    assert "shell=True" not in src
