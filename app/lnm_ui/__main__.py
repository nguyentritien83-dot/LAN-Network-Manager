"""python -m lnm_ui [--data-dir DIR] [--port N] [--open]  (chi Demo/Fixture; chi lang nghe 127.0.0.1)"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lnm_ui.app_core import AppController          # noqa: E402
from lnm_ui.server import serve                      # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="lnm_ui", description="LAN Network Manager - giao dien Demo/Fixture (B6)")
    ap.add_argument("--data-dir", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lnm_data"),
                    help="thu muc du lieu (kho JSON, log, bao cao). Mac dinh: <thu muc ung dung>\\lnm_data")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="mo trinh duyet mac dinh")
    a = ap.parse_args(argv)
    if not (0 <= a.port <= 65535):
        print("Port khong hop le")
        return 2
    try:
        ctl = AppController(a.data_dir)
    except Exception as e:                               # noqa: BLE001
        print("Khong khoi dong duoc: %s: %s" % (type(e).__name__, e))
        return 3
    try:
        serve(ctl, a.port, a.open)
    except OSError as e:                                 # cong bi chiem / bi chan: bao gon, khong in Traceback
        print("Khong mo duoc cong %d tren 127.0.0.1 (co the dang duoc dung boi chuong trinh khac hoac ban LNM khac): %s. "
              "Dung --port <so khac> hoac dong ban dang chay." % (a.port, type(e).__name__))
        try:
            ctl.close()
        finally:
            pass
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
