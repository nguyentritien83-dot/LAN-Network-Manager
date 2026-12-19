"""Lop loi dung chung cua LNM prototype (B1). Thong bao loi KHONG bao gio chua gia tri bi mat."""
from __future__ import annotations


class LnmError(Exception):
    """Goc cua moi loi do LNM chu dong nem ra."""


class ConfigError(LnmError):
    """Cau hinh khong hop le hoac thieu."""


class StorageError(LnmError):
    """Loi doc/ghi kho JSON."""


class ModuleError(LnmError):
    """Loi khai bao hoac khoi chay module."""
