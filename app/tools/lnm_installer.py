"""Cai dat/go cai dat LNM tu CHINH file exe duy nhat (theo tung nguoi dung, KHONG can Administrator, khong sua PATH/dich vu/tuong lua).
  LNM_B8_Setup.exe                 (bam dup)  -> menu: 1 Cai dat | 2 Chay ngay khong cai | 3 Thoat
  LNM_B8_Setup.exe install [--silent] [--dest DIR] [--no-shortcuts] [--no-registry]
  LNM_B8.exe uninstall [--silent]  (hoac Cai dat > Ung dung > LAN Network Manager > Go cai dat)
Cai vao %LOCALAPPDATA%\\Programs\\LNM ; shortcut Desktop + Start Menu ; muc Go cai dat trong HKCU. Du lieu o %LOCALAPPDATA%\\LNM\\data KHONG BAO GIO bi dong toi.
Ban cu duoc doi ten *.bak_<gio> (khong xoa). Go cai dat chi doi ten exe thanh *.removed_<gio> va xoa shortcut + muc registry do chinh bo cai tao ra."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from typing import Callable, Dict, Optional

APP_NAME = "LAN Network Manager"
EXE_NAME = "LNM_B8.exe"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\LNM_B8"
VERSION = "B8.6"


def default_install_dir() -> str:
    env = os.environ.get("LNM_INSTALL_DIR")
    if env:
        return os.path.abspath(env)
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "Programs", "LNM")


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def running_from_install_dir(exe: Optional[str] = None, dest: Optional[str] = None) -> bool:
    return _same(os.path.dirname(os.path.abspath(exe or sys.executable)), dest or default_install_dir())


def shortcut_paths() -> Dict[str, str]:
    """Hai shortcut do bo cai tao (tim bang API Windows de dung ca khi Desktop nam trong OneDrive)."""
    ps = ("$d=[Environment]::GetFolderPath('Desktop'); $m=[Environment]::GetFolderPath('Programs'); "
          "Write-Output $d; Write-Output $m")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30).stdout.split("\n")
    d, m = out[0].strip(), out[1].strip()
    return {"desktop": os.path.join(d, APP_NAME + ".lnk"), "startmenu": os.path.join(m, APP_NAME + ".lnk")}


def make_shortcuts(exe: str) -> Dict[str, str]:
    paths = shortcut_paths()
    env = dict(os.environ, LNM_SC_EXE=exe, LNM_SC_WD=os.path.dirname(exe))
    for key, p in paths.items():
        env["LNM_SC_PATH"] = p
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNM_SC_PATH); $s.TargetPath=$env:LNM_SC_EXE; "
              "$s.WorkingDirectory=$env:LNM_SC_WD; $s.IconLocation=$env:LNM_SC_EXE+',0'; $s.WindowStyle=7; $s.Description='LAN Network Manager'; $s.Save()")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, env=env, timeout=60)
        if r.returncode != 0:
            raise RuntimeError("Khong tao duoc shortcut %s" % key)
    return paths


def write_registry(exe: str, install_dir: str) -> None:
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
        winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, "Phong CNTT")
        winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, install_dir)
        winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, exe)
        winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, '"%s" uninstall' % exe)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)


def delete_registry() -> None:
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REG_KEY)
    except FileNotFoundError:
        pass


def install(src_exe: str, dest_dir: str, shortcuts: Optional[Callable[[str], Dict[str, str]]] = make_shortcuts,
            registry: Optional[Callable[[str, str], None]] = write_registry, log: Callable[[str], None] = print) -> str:
    """Chep src_exe vao dest_dir\\LNM_B8.exe. Tra duong dan exe da cai. Khong ghi de: ban cu doi ten .bak_<gio>."""
    if not os.path.isfile(src_exe):
        raise FileNotFoundError("Khong thay file nguon")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, EXE_NAME)
    if _same(src_exe, dest):
        raise ValueError("Dang chay tu thu muc cai dat; khong can cai lai.")
    if os.path.exists(dest):
        bak = "%s.bak_%s" % (dest, time.strftime("%Y%m%d_%H%M%S"))
        os.replace(dest, bak)                     # doi ten duoc ca khi exe cu dang chay; khong xoa
        log("Da doi ten ban cu thanh: %s" % bak)
    tmp = dest + ".tmp"
    shutil.copy2(src_exe, tmp)
    os.replace(tmp, dest)
    log("Da cai: %s" % dest)
    if shortcuts:
        for k, p in shortcuts(dest).items():
            log("Shortcut %s: %s" % (k, p))
    if registry:
        registry(dest, dest_dir)
        log("Da dang ky muc Go cai dat (Cai dat > Ung dung).")
    return dest


def uninstall(dest_dir: str, remove_shortcuts: Optional[Callable[[], Dict[str, str]]] = shortcut_paths,
              unregister: Optional[Callable[[], None]] = delete_registry, log: Callable[[str], None] = print) -> None:
    exe = os.path.join(dest_dir, EXE_NAME)
    if remove_shortcuts:
        try:
            for k, p in remove_shortcuts().items():
                if os.path.isfile(p):
                    os.remove(p)
                    log("Da go shortcut %s" % k)
        except (OSError, subprocess.SubprocessError, IndexError):
            log("CANH BAO: khong tim/go duoc shortcut (hay xoa tay shortcut 'LAN Network Manager' tren Desktop/Start Menu).")
    if unregister:
        try:
            unregister()
            log("Da go muc dang ky Go cai dat.")
        except (OSError, ImportError):
            log("CANH BAO: khong go duoc muc dang ky Go cai dat.")
    if os.path.isfile(exe):
        gone = "%s.removed_%s" % (exe, time.strftime("%Y%m%d_%H%M%S"))
        os.replace(exe, gone)
        log("Da doi ten chuong trinh thanh: %s (tu xoa neu muon). Du lieu KHONG bi dong toi." % gone)
    else:
        log("Khong thay chuong trinh o %s" % dest_dir)


def _argval(args, name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def cli(args, exe: Optional[str] = None) -> int:
    exe = exe or sys.executable
    silent = "--silent" in args
    dest_dir = os.path.abspath(_argval(args, "--dest", default_install_dir()))
    if args[0] == "install":
        try:
            dest = install(exe, dest_dir, None if "--no-shortcuts" in args else make_shortcuts, None if "--no-registry" in args else write_registry)
        except Exception as e:                                          # noqa: BLE001
            print("Cai dat THAT BAI: %s" % e)
            return 1
        if not silent and sys.stdin and sys.stdin.isatty():
            if input("Mo LAN Network Manager ngay bay gio? [Y/n] ").strip().lower() in ("", "y", "yes", "c", "co"):
                subprocess.Popen([dest], cwd=os.path.dirname(dest), close_fds=True)
        return 0
    if not silent and sys.stdin and sys.stdin.isatty():
        if input("Go cai dat LAN Network Manager (giu nguyen du lieu)? [y/N] ").strip().lower() not in ("y", "yes", "c", "co"):
            print("Da huy.")
            return 0
    try:
        uninstall(dest_dir)
    except Exception as e:                                              # noqa: BLE001
        print("Go cai dat THAT BAI: %s" % e)
        return 1
    return 0


def menu(exe: Optional[str] = None) -> Optional[int]:
    """Bam dup file Setup: hoi cai dat hay chay ngay. Tra ma thoat, hoac None = chay ung dung."""
    exe = exe or sys.executable
    print("=== %s (%s) ===\n  1) Cai dat vao may nay (khuyen dung): shortcut Desktop + Start Menu\n  2) Chay ngay, khong cai\n  3) Thoat" % (APP_NAME, VERSION))
    c = input("Chon [1/2/3] (Enter = 1): ").strip() or "1"
    if c == "1":
        return cli(["install"], exe)
    if c == "2":
        return None
    return 0
