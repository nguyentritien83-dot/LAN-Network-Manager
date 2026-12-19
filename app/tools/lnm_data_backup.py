"""LNM B7 - sao luu / phuc hoi thu muc du lieu chay thu (chi thu vien chuan). Khong ket noi mang.
  python tools/lnm_data_backup.py backup  --data-dir D --out-dir O      -> O/lnm_backup-<thoi gian>.zip (khong bao gio ghi de tep co san)
  python tools/lnm_data_backup.py restore --zip Z --data-dir T          -> T phai chua ton tai hoac rong (khong ghi de du lieu)
  python tools/lnm_data_backup.py verify  --zip Z                       -> kiem tra SHA256 tung tep trong goi
Nen DONG ung dung truoc khi sao luu/phuc hoi. Ma thoat: 0 OK, 2 tham so/dieu kien khong hop le, 3 loi (hong goi, khong khop hash, I/O).
Goi sao luu co the chua dia chi IP/ten thiet bi cua fixture hoac du lieu chay thu: bao quan nhu du lieu noi bo."""
import argparse
import hashlib
import json
import os
import sys
import zipfile
from datetime import datetime

MANIFEST = "MANIFEST.json"


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _inside(child, parent):
    c, p = os.path.realpath(child), os.path.realpath(parent)
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:                       # khac o dia tren Windows
        return False


def backup(data_dir, out_dir):
    if not os.path.isdir(data_dir):
        raise SystemExit_("Thu muc du lieu khong ton tai: %s" % data_dir, 2)
    if _inside(out_dir, data_dir):
        raise SystemExit_("Thu muc dich khong duoc nam trong thu muc du lieu.", 2)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "lnm_backup-" + datetime.now().strftime("%Y%m%dT%H%M%S%f") + ".zip")
    files = []
    for dp, dn, fn in os.walk(data_dir):
        dn.sort()
        for f in sorted(fn):
            p = os.path.join(dp, f)
            if os.path.islink(p):
                continue                      # khong theo lien ket bieu tuong
            files.append((os.path.relpath(p, data_dir).replace(os.sep, "/"), p))
    manifest = {"format": 1, "created": datetime.now().astimezone().isoformat(), "files": {rel: _sha(p) for rel, p in files}}
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:       # "x": loi neu da ton tai
        for rel, p in files:
            z.write(p, "data/" + rel)
        z.writestr(MANIFEST, json.dumps(manifest, indent=1))
    return out, len(files)


class SystemExit_(Exception):
    def __init__(self, msg, code):
        super().__init__(msg)
        self.code = code


def _read_manifest(z):
    try:
        m = json.loads(z.read(MANIFEST).decode("utf-8"))
        assert isinstance(m["files"], dict)
        return m
    except Exception:                         # noqa: BLE001
        raise SystemExit_("Goi sao luu khong hop le (thieu/hong MANIFEST).", 3)


def verify(zip_path):
    try:
        z = zipfile.ZipFile(zip_path)
    except (OSError, zipfile.BadZipFile) as e:
        raise SystemExit_("Khong mo duoc goi: %s" % type(e).__name__, 3)
    with z:
        m = _read_manifest(z)
        names = {n for n in z.namelist() if n != MANIFEST}
        if names != {"data/" + r for r in m["files"]}:
            raise SystemExit_("Danh sach tep trong goi khong khop MANIFEST.", 3)
        for rel, h in m["files"].items():
            if hashlib.sha256(z.read("data/" + rel)).hexdigest() != h:
                raise SystemExit_("Sai SHA256: %s" % rel, 3)
    return len(m["files"])


def restore(zip_path, data_dir):
    if os.path.exists(data_dir) and (not os.path.isdir(data_dir) or os.listdir(data_dir)):
        raise SystemExit_("Thu muc dich phai chua ton tai hoac rong (khong ghi de du lieu): %s" % data_dir, 2)
    n = verify(zip_path)
    base = os.path.abspath(data_dir)
    os.makedirs(base, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for rel in _read_manifest(z)["files"]:
            if rel.startswith("/") or "\\" in rel or ".." in rel.split("/") or ":" in rel:
                raise SystemExit_("Duong dan khong an toan trong goi: %s" % rel, 3)
            dest = os.path.abspath(os.path.join(base, *rel.split("/")))
            if not _inside(dest, base):
                raise SystemExit_("Duong dan thoat khoi thu muc dich: %s" % rel, 3)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(z.read("data/" + rel))
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sao luu/phuc hoi du lieu LNM")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup"); b.add_argument("--data-dir", required=True); b.add_argument("--out-dir", required=True)
    r = sub.add_parser("restore"); r.add_argument("--zip", required=True); r.add_argument("--data-dir", required=True)
    v = sub.add_parser("verify"); v.add_argument("--zip", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "backup":
            out, n = backup(a.data_dir, a.out_dir)
            print("Da sao luu %d tep -> %s" % (n, out))
        elif a.cmd == "restore":
            print("Da phuc hoi %d tep vao %s" % (restore(a.zip, a.data_dir), a.data_dir))
        else:
            print("Goi hop le: %d tep" % verify(a.zip))
    except SystemExit_ as e:
        print("LOI: %s" % e)
        return e.code
    except OSError as e:
        print("LOI I/O: %s" % type(e).__name__)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
