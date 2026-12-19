"""Diem vao de dong goi .exe (PyInstaller). Goi lnm_ui.__main__.main voi mac dinh phu hop khi chay tu .exe:
  - du lieu o %LOCALAPPDATA%\\LNM\\data (khong ghi vao thu muc tam cua .exe),
  - tu mo trinh duyet (tat bang bien moi truong LNM_NO_OPEN=1 hoac them --no-open).
Chi Demo/Fixture + Giam sat (ping thiet bi do nguoi dung chon). Chua duoc kiem thu tren Windows."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # chay truc tiep: thay duoc lnm_ui / lnm


def _default_data_dir() -> str:
    env = os.environ.get("LNM_DATA_DIR")          # B8.3: cho phep dung lai du lieu hien co (vd D:\\LNM\\data)
    if env:
        return os.path.abspath(env)
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "LNM", "data")


def run(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
    if args and args[0] == "notify":                       # B8.4: cong cu thong bao dien thoai (token nhap tai may, DPAPI)
        import lnm_notify_tool
        return lnm_notify_tool.main(args[1:])
    if args and args[0] in ("install", "uninstall"):        # B8.6: cai dat/go cai dat tu chinh file exe (theo nguoi dung, khong can Administrator)
        import lnm_installer
        return lnm_installer.cli(args)
    if not args and getattr(sys, "frozen", False) and sys.stdin and sys.stdin.isatty() and not os.environ.get("LNM_NONINTERACTIVE"):
        import lnm_installer
        if not lnm_installer.running_from_install_dir():
            rc = lnm_installer.menu()
            if rc is not None:
                return rc
    if "--data-dir" not in args:
        args += ["--data-dir", _default_data_dir()]
    no_open = "--no-open" in args or os.environ.get("LNM_NO_OPEN") == "1"
    args = [a for a in args if a != "--no-open"]
    if not no_open and "--open" not in args:
        args.append("--open")
    from lnm_ui.__main__ import main
    return main(args)


if __name__ == "__main__":
    sys.exit(run())
