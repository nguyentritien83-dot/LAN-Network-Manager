"""Bao ve credential bang Windows DPAPI (pham vi nguoi dung hien tai). Khong thu vien ngoai (ctypes)."""
from __future__ import annotations

import os
import sys

_ENTROPY = b"LNM-NOTIFY-TELEGRAM-v1"


class DpapiError(Exception):
    pass


def available() -> bool:
    return sys.platform == "win32"


def _blob(data: bytes):
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _call(fn_name: str, data: bytes) -> bytes:
    if not available():
        raise DpapiError("DPAPI chi co tren Windows")
    import ctypes
    from ctypes import wintypes
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    din, keep1 = _blob(data)
    ent, keep2 = _blob(_ENTROPY)
    out_cls = type(din)
    dout = out_cls()
    fn = getattr(crypt32, fn_name)
    fn.argtypes = [ctypes.POINTER(out_cls), ctypes.c_void_p, ctypes.POINTER(out_cls), ctypes.c_void_p, ctypes.c_void_p,
                   wintypes.DWORD, ctypes.POINTER(out_cls)]
    fn.restype = wintypes.BOOL
    # CRYPTPROTECT_UI_FORBIDDEN = 0x1 : khong bao gio hien hop thoai
    if not fn(ctypes.byref(din), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(dout)):
        raise DpapiError("DPAPI that bai (ma loi %d)" % ctypes.GetLastError())
    try:
        return ctypes.string_at(dout.pbData, dout.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(dout.pbData, ctypes.c_void_p))
        del keep1, keep2


def protect(data: bytes) -> bytes:
    return _call("CryptProtectData", data)


def unprotect(data: bytes) -> bytes:
    return _call("CryptUnprotectData", data)


def secure_write(path: str, blob: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(blob)
    os.replace(tmp, path)
