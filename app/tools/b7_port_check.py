"""LNM B7.1 - kiem tra cong 127.0.0.1:<port> bang BIND THUC TE (khong dua vao thong bao/trang thai cu). Chi thu vien chuan, chi 127.0.0.1.
In 1 dong JSON: {"state": "FREE"|"IN_USE"|"ERROR", "detail": "..."}. Ma thoat: 0 = FREE, 1 = IN_USE, 2 = ERROR (tham so/loi khac)."""
import argparse
import errno
import json
import os
import socket
import sys

IN_USE_CODES = {errno.EADDRINUSE, 10048, 10013}      # 10048 WSAEADDRINUSE; 10013 WSAEACCES (cong dang bi giu doc quyen tren Windows)


def check(port):
    if not isinstance(port, int) or not (1 <= port <= 65535):
        return {"state": "ERROR", "detail": "port khong hop le"}
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)     # TIME_WAIT khong duoc tinh la dang chiem cong
        try:
            s.bind(("127.0.0.1", port))
            s.listen(1)
        except OSError as e:
            code = e.errno if e.errno is not None else getattr(e, "winerror", None)
            if code in IN_USE_CODES or getattr(e, "winerror", None) in IN_USE_CODES:
                return {"state": "IN_USE", "detail": "bind that bai: cong dang bi chiem (ma %s)" % code}
            return {"state": "ERROR", "detail": "bind that bai ma %s: %s" % (code, type(e).__name__)}
        return {"state": "FREE", "detail": "bind thanh cong tren 127.0.0.1:%d" % port}
    finally:
        s.close()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    a = ap.parse_args(argv)
    r = check(a.port)
    print(json.dumps(r))
    return {"FREE": 0, "IN_USE": 1}.get(r["state"], 2)


if __name__ == "__main__":
    sys.exit(main())
