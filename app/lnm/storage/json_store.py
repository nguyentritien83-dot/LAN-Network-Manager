"""Kho JSON cho lich su (B1) - ghi nguyen tu, co sao luu truoc khi ghi de.

Quy trinh write(): kiem tra ten + du lieu -> tuan tu hoa -> ghi tep tam cung thu muc + fsync
-> sao luu ban cu -> os.replace (nguyen tu) -> don bo sao luu cu. Loi o bat ky buoc nao truoc os.replace
deu giu nguyen tep goc, va tep tam duoc xoa.
Khong luu truong nhay cam (mat khau, khoa, token...). Khong dung database.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import time
from datetime import datetime
from typing import Any, List

from lnm.core.errors import StorageError
from lnm.core.logging_setup import is_sensitive_key

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,63}$")
# Ten thiet bi dac biet cua Windows: khong tao duoc tep nhu "con.json" (B5).
_WIN_RESERVED = {"con", "prn", "aux", "nul"} | {"com%d" % i for i in range(1, 10)} | {"lpt%d" % i for i in range(1, 10)}
_REPLACE_TRIES = 5          # Windows: tep dich co the bi khoa tam thoi (antivirus, trinh xem) -> thu lai co gioi han
_REPLACE_WAIT = 0.1


def _find_sensitive_key(obj: Any) -> str:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if is_sensitive_key(k):
                return str(k)
            f = _find_sensitive_key(v)
            if f:
                return f
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            f = _find_sensitive_key(v)
            if f:
                return f
    return ""


class JsonStore:
    def __init__(self, base_dir: str, backup_keep: int = 5):
        if not isinstance(backup_keep, int) or isinstance(backup_keep, bool) or backup_keep < 1:
            raise StorageError("backup_keep phai la so nguyen >= 1.")
        self.base_dir = os.path.abspath(base_dir)
        self.backup_keep = backup_keep
        self._lock = threading.Lock()
        os.makedirs(self.base_dir, exist_ok=True)

    def _path(self, name: str) -> str:
        if not isinstance(name, str) or not _NAME.match(name):
            raise StorageError("Ten kho khong hop le (chi chu, so, _ va -).")
        low = name.lower()          # Windows khong phan biet hoa thuong: dung mot ten tep duy nhat tren moi he dieu hanh
        if low in _WIN_RESERVED:
            raise StorageError("Ten kho trung ten thiet bi dac biet cua Windows.")
        return os.path.join(self.base_dir, low + ".json")

    def list_backups(self, name: str) -> List[str]:
        """Danh sach duong dan sao luu, cu nhat truoc."""
        path = self._path(name)
        prefix = os.path.basename(path) + "."
        out = [os.path.join(self.base_dir, f) for f in os.listdir(self.base_dir)
               if f.startswith(prefix) and f.endswith(".bak")]
        return sorted(out)

    def read(self, name: str, default: Any = None) -> Any:
        path = self._path(name)
        if not os.path.exists(path):
            return default
        try:
            with open(path, "r", encoding="utf-8-sig") as f:        # utf-8-sig: chap nhan tep co BOM (Notepad)
                return json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise StorageError("Tep '%s' bi hong (khong phai JSON hop le); co the khoi phuc tu ban sao luu." % name)
        except OSError as e:
            raise StorageError("Khong doc duoc tep '%s' (%s)." % (name, type(e).__name__))

    def write(self, name: str, data: Any) -> None:
        path = self._path(name)
        bad = _find_sensitive_key(data)
        if bad:
            raise StorageError("Khong luu du lieu co truong nhay cam: %s" % bad)
        try:
            payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        except (TypeError, ValueError) as e:
            raise StorageError("Du lieu khong tuan tu hoa duoc thanh JSON (%s)." % type(e).__name__)

        with self._lock:
            tmp = None
            try:
                fd, tmp = tempfile.mkstemp(dir=self.base_dir, prefix="." + name + ".", suffix=".tmp")
                with os.fdopen(fd, "wb") as f:
                    f.write(payload)
                    f.flush()
                    os.fsync(f.fileno())
                if os.path.exists(path):
                    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
                    # dong ho thô (Windows) co the trung moc: them so thu tu LON HON moi ban cung moc (khong de len, giu dung thu tu)
                    same = [os.path.basename(b) for b in self.list_backups(name) if os.path.basename(b).startswith("%s.%s" % (os.path.basename(path), stamp))]
                    n = 0
                    for b in same:
                        tail = b[len("%s.%s" % (os.path.basename(path), stamp)):-len(".bak")]
                        n = max(n, int(tail[1:]) + 1 if tail.startswith("_") and tail[1:].isdigit() else 1)
                    bak = "%s.%s.bak" % (path, stamp) if n == 0 else "%s.%s_%03d.bak" % (path, stamp, n)
                    shutil.copy2(path, bak)
                self._replace(tmp, path)
                tmp = None
            except StorageError:
                raise
            except Exception as e:
                raise StorageError("Ghi tep '%s' that bai (%s); tep goc khong bi thay doi." % (name, type(e).__name__))
            finally:
                if tmp and os.path.exists(tmp):
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
            self._prune(name)

    @staticmethod
    def _replace(src: str, dst: str) -> None:
        """os.replace, thu lai co gioi han CHI khi PermissionError (tep dich dang bi khoa tren Windows)."""
        for i in range(_REPLACE_TRIES):
            try:
                os.replace(src, dst)
                return
            except PermissionError:
                if i == _REPLACE_TRIES - 1:
                    raise
                time.sleep(_REPLACE_WAIT)

    def _prune(self, name: str) -> None:
        backups = self.list_backups(name)
        for old in backups[:-self.backup_keep]:
            try:
                os.unlink(old)
            except OSError:
                pass

    def restore_latest_backup(self, name: str) -> str:
        """Khoi phuc tu ban sao luu moi nhat HOP LE; tra ve duong dan ban da dung."""
        for cand in reversed(self.list_backups(name)):
            try:
                with open(cand, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                continue
            self.write(name, data)
            return cand
        raise StorageError("Khong co ban sao luu hop le cho '%s'." % name)
