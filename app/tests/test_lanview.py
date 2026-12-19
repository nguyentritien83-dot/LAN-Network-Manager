from lnm_ui import lanview as L

ARP = """Interface: 192.168.1.2 --- 0xa
  192.168.1.5           e8-9c-25-33-05-9e     dynamic
  169.254.130.227       1c-1b-0d-3d-21-cc     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
"""


def test_parse_bo_broadcast_multicast():
    assert sorted(sum(L.parse_arp(ARP).values(), [])) == ["169.254.130.227", "192.168.1.5"]


def test_luu_ghi_chu_thiet_bi_moi_va_doi_ip(tmp_path):
    d, names = str(tmp_path), lambda ips: {"192.168.1.5": "pc-ke-toan"}
    L.refresh(d, lambda: ARP, names)
    L.set_label(d, "E8-9C-25-33-05-9E", "Ke toan")
    new = ARP.replace("192.168.1.5 ", "192.168.1.9 ") + "  192.168.1.7  14-49-bc-63-a2-16  dynamic\n"
    db = L.refresh(d, lambda: new, lambda ips: {})
    a, b = db["devices"]["E8-9C-25-33-05-9E"], db["devices"]["14-49-BC-63-A2-16"]
    assert (a["label"], a["name"], a["old_ip"], a["new"]) == ("Ke toan", "pc-ke-toan", "192.168.1.5", False)
    assert b["new"]


def test_lanview_chi_chay_dung_lenh_arp_co_dinh():
    src = open(L.__file__, encoding="utf-8").read()
    assert src.count("subprocess.run(") == 1 and 'subprocess.run(["arp", "-a"], capture_output=True, timeout=20)' in src
    for bad in ("shell=True", "os.system", "Popen", "eval(", "exec(", "urllib", "pysnmp", "paramiko"):
        assert bad not in src
