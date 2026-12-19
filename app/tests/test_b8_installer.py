"""B8.6: bo cai dat trong chinh file exe duy nhat. Phan Windows (shortcut, registry) duoc thay bang ham gia; KHONG cham may that."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import lnm_installer as I                                         # noqa: E402


@pytest.fixture
def src(tmp_path):
    p = tmp_path / "LNM_B8_Setup.exe"
    p.write_bytes(b"MZ-fake-exe-v1")
    return str(p)


def test_cai_dat_chep_exe_va_goi_shortcut_registry(tmp_path, src):
    calls, dest_dir, logs = {}, str(tmp_path / "Programs" / "LNM"), []
    dest = I.install(src, dest_dir, shortcuts=lambda e: calls.setdefault("sc", e) and {"desktop": "d.lnk"}, registry=lambda e, d: calls.setdefault("reg", (e, d)), log=logs.append)
    assert dest == os.path.join(dest_dir, "LNM_B8.exe") and open(dest, "rb").read() == b"MZ-fake-exe-v1"
    assert calls["sc"] == dest and calls["reg"] == (dest, dest_dir) and not os.path.exists(dest + ".tmp")


def test_cai_lai_doi_ten_ban_cu_khong_xoa(tmp_path, src):
    d = str(tmp_path / "LNM")
    I.install(src, d, None, None, log=lambda m: None)
    open(src, "wb").write(b"MZ-fake-exe-v2")
    I.install(src, d, None, None, log=lambda m: None)
    names = sorted(os.listdir(d))
    assert len(names) == 2 and open(os.path.join(d, "LNM_B8.exe"), "rb").read() == b"MZ-fake-exe-v2"
    bak = [n for n in names if ".bak_" in n][0]
    assert open(os.path.join(d, bak), "rb").read() == b"MZ-fake-exe-v1"


def test_khong_cai_de_len_chinh_no_va_thieu_nguon(tmp_path, src):
    d = str(tmp_path / "LNM")
    dest = I.install(src, d, None, None, log=lambda m: None)
    with pytest.raises(ValueError):
        I.install(dest, d, None, None, log=lambda m: None)
    with pytest.raises(FileNotFoundError):
        I.install(str(tmp_path / "none.exe"), d, None, None)


def test_go_cai_dat_doi_ten_exe_xoa_shortcut_va_registry_giu_du_lieu(tmp_path, src):
    d = str(tmp_path / "LNM")
    I.install(src, d, None, None, log=lambda m: None)
    data = tmp_path / "data"; data.mkdir(); (data / "keep.json").write_text("{}")
    lnk = tmp_path / "LAN Network Manager.lnk"; lnk.write_text("x")
    reg = []
    I.uninstall(d, remove_shortcuts=lambda: {"desktop": str(lnk)}, unregister=lambda: reg.append(1), log=lambda m: None)
    assert not lnk.exists() and reg == [1]
    assert not os.path.exists(os.path.join(d, "LNM_B8.exe")) and any(".removed_" in n for n in os.listdir(d))
    assert (data / "keep.json").exists()                          # du lieu khong bi dong toi


def test_nhan_biet_dang_chay_tu_thu_muc_cai_dat(tmp_path, monkeypatch):
    monkeypatch.setenv("LNM_INSTALL_DIR", str(tmp_path / "LNM"))
    assert I.running_from_install_dir(str(tmp_path / "LNM" / "LNM_B8.exe"))
    assert not I.running_from_install_dir(str(tmp_path / "Downloads" / "LNM_B8_Setup.exe"))


def test_cli_install_silent_khong_hoi_va_khong_dong_toi_he_thong(tmp_path, src, capsys):
    d = str(tmp_path / "LNM")
    assert I.cli(["install", "--silent", "--dest", d, "--no-shortcuts", "--no-registry"], exe=src) == 0
    assert os.path.isfile(os.path.join(d, "LNM_B8.exe")) and "Da cai" in capsys.readouterr().out
    assert I.cli(["install", "--silent", "--dest", d, "--no-shortcuts", "--no-registry"], exe=os.path.join(d, "LNM_B8.exe")) == 1   # cai len chinh no


def test_ma_cai_dat_khong_dung_shell_khong_sua_path_hay_quyen_admin():
    s = open(os.path.join(ROOT, "tools", "lnm_installer.py"), encoding="utf-8").read()
    assert "shell=True" not in s and "setx" not in s.lower() and "HKEY_LOCAL_MACHINE" not in s and "runas" not in s.lower()
    assert "os.remove(p)" in s and s.count("os.remove") == 1 and "rmtree" not in s      # chi xoa 2 shortcut do bo cai tao


def test_dong_goi_mot_file_co_spec_va_bat():
    sp = open(os.path.join(ROOT, "exe_build", "lnm_b8_single.spec"), encoding="utf-8").read()
    assert "name=\"LNM_B8_Setup\"" in sp and "COLLECT" not in sp and "lnm_installer" in sp
    assert os.path.isfile(os.path.join(ROOT, "exe_build", "BUILD_LNM_B8_SINGLE_EXE.bat"))


def test_go_cai_dat_van_tiep_tuc_khi_khong_co_powershell(tmp_path, src):
    d = str(tmp_path / "LNM")
    I.install(src, d, None, None, log=lambda m: None)
    logs = []
    def boom():
        raise FileNotFoundError("powershell")
    I.uninstall(d, remove_shortcuts=boom, unregister=boom, log=logs.append)
    assert any("CANH BAO" in m for m in logs) and any(".removed_" in n for n in os.listdir(d))
