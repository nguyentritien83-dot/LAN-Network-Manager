"""LNM B5 - Cong cu kiem tra NEN TANG tren may Windows (hoac Linux). CHI doc thong tin va tao/xoa tep TRONG mot thu muc tam moi.

KHONG ket noi mang, KHONG dung thu muc he thong/du lieu that, KHONG can quyen quan tri. Chay:  python tools\\platform_probe.py
Ket qua in ra man hinh dang JSON (co the chuyen huong vao tep). Moi muc: PASS / FAIL / NOT_APPLICABLE; khong tu 'giả lap'.
"""
import json
import locale
import os
import platform
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lnm.core.errors import StorageError          # noqa: E402
from lnm.storage.json_store import JsonStore      # noqa: E402


def check(name, fn, out):
    try:
        res = fn()
        out[name] = {"result": "PASS" if res is True or res is None else ("NOT_APPLICABLE" if res == "NA" else "FAIL"), "detail": None if res in (True, None) else str(res)}
    except Exception as e:                           # noqa: BLE001
        out[name] = {"result": "FAIL", "detail": "%s: %s" % (type(e).__name__, e)}


def main():
    out = {"environment": {"python": sys.version.split()[0], "implementation": platform.python_implementation(), "bits": platform.architecture()[0],
                           "system": platform.system(), "release": platform.release(), "version": platform.version(), "machine": platform.machine(),
                           "filesystem_encoding": sys.getfilesystemencoding(), "preferred_encoding": locale.getpreferredencoding(False),
                           "stdout_encoding": getattr(sys.stdout, "encoding", None)}, "checks": {}}
    ck = out["checks"]
    base = tempfile.mkdtemp(prefix="lnm_probe_ Dữ liệu ")                 # co dau + khoang trang
    try:
        st = JsonStore(os.path.join(base, "Bệnh viện Phúc An"))

        def c_unicode():
            st.write("v", {"t": "Phòng CNTT – Tầng 2"})
            return st.read("v") == {"t": "Phòng CNTT – Tầng 2"}

        def c_atomic_backup():
            st.write("a", {"v": 1})
            st.write("a", {"v": 2})
            return st.read("a") == {"v": 2} and len(st.list_backups("a")) == 1 and st.restore_latest_backup("a") and st.read("a") == {"v": 1}

        def c_bom():
            with open(st._path("b"), "wb") as f:
                f.write(b"\xef\xbb\xbf" + b'{"x": 1}\r\n')
            return st.read("b") == {"x": 1}

        def c_reserved():
            try:
                st.write("con", {})
            except StorageError:
                return True
            return "ten 'con' duoc chap nhan"

        def c_case():
            st.write("Abc", {"v": 1})
            st.write("abC", {"v": 2})
            return st.read("ABC") == {"v": 2} and len([f for f in os.listdir(st.base_dir) if f.lower() == "abc.json"]) == 1

        def c_locked_target():
            """Mo tep dich bang mot handle dang giu -> thu ghi. Tren Windows: PermissionError -> StorageError, tep goc nguyen ven."""
            st.write("l", {"v": 1})
            h = open(st._path("l"), "rb")
            try:
                try:
                    st.write("l", {"v": 2})
                    outcome = "ghi-duoc"                   # POSIX: duoc phep; Windows mong doi bi tu choi
                except StorageError:
                    outcome = "tu-choi"
            finally:
                h.close()
            if platform.system() == "Windows":
                return outcome == "tu-choi" and st.read("l") == {"v": 1} and not [f for f in os.listdir(st.base_dir) if f.endswith(".tmp")] or "Windows: ket qua '%s'" % outcome
            return "NA"

        def c_maxpath():
            d = base
            while len(d) < 240:
                d = os.path.join(d, "x" * 20)
            try:
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, "t.txt"), "w") as f:
                    f.write("x")
                return "duong dan %d ky tu: tao duoc (da bat long path?)" % len(d) if False else True
            except OSError as e:
                return "duong dan >240 ky tu khong tao duoc (%s) - dat thu muc du lieu ngan" % type(e).__name__

        def c_crlf_csv():
            import csv
            p = os.path.join(base, "t.csv")
            with open(p, "w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerow(["a", "bé"])
            raw = open(p, "rb").read()
            return raw.endswith(b"\r\n") and raw.count(b"\r\r") == 0

        for n, f in (("unicode_path_and_text", c_unicode), ("atomic_write_backup_restore", c_atomic_backup), ("utf8_bom_read", c_bom),
                     ("windows_reserved_names_rejected", c_reserved), ("case_insensitive_single_file", c_case),
                     ("locked_target_file", c_locked_target), ("csv_line_endings", c_crlf_csv), ("long_path_240", c_maxpath)):
            check(n, f, ck)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    out["summary"] = {"PASS": sum(1 for v in ck.values() if v["result"] == "PASS"), "FAIL": sum(1 for v in ck.values() if v["result"] == "FAIL"),
                      "NOT_APPLICABLE": sum(1 for v in ck.values() if v["result"] == "NOT_APPLICABLE")}
    sys.stdout.write(json.dumps(out, ensure_ascii=True, indent=2) + "\n")
    return 1 if out["summary"]["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
