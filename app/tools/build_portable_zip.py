"""Dung goi chay thu PORTABLE (zip) cho LNM B6/B7 - KHONG phai bo cai dat (installer). Chi dung thu vien chuan.

Goi chua ma nguon + fixture + tai lieu + run_lnm.bat + SHA256SUMS.txt. May dich can Python 3.9+ (64-bit) da cai.
Cach dung:  python tools/build_portable_zip.py [--out dist/LNM_B7_portable.zip] [--root-name LNM_B7]
"""
import argparse
import hashlib
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INCLUDE_DIRS = ["lnm", "lnm_ui", "fixtures", "tools", "tests"]
INCLUDE_FILES = ["run_lnm.bat", "config.example.json", "CHANGELOG.md", "DEPLOY_WINDOWS.md", "B5_FINAL_STATUS.md", "B6_IMPLEMENTATION_REPORT.md",
                 "B6_TEST_REPORT.md", "B6_HANDOVER_REPORT.md", "README_B6.txt",
                 "B7_IMPLEMENTATION_REPORT.md", "B7_WINDOWS_TEST_REPORT.md", "B7_OPERATIONAL_READINESS.md", "B7_RUNBOOK.md",
                 "B7_1_UI_CHECKLIST.md", "B7_1_HANDOVER.md",
                 "B7_2_REPRODUCTION_REPORT.md", "B7_2_WINDOWS_REPRO_REPORT.md", "B7_3_REPORT.md",
                 "B7_4_WINDOWS_PILOT_REPORT.md", "B7_5_TECHNICAL_REPORT.md", "B7_BACKLOG.md",
                 "B7_7_REPORT.md", "B7_WINDOWS_RESULT_20261216.md", "LAB_DESIGN.md"]
SKIP_PARTS = {"__pycache__", ".pytest_cache", "results", "dist", "lnm_data"}


def collect():
    out = []
    for d in INCLUDE_DIRS:
        for dp, dn, fs in os.walk(os.path.join(ROOT, d)):
            dn[:] = sorted(x for x in dn if x not in SKIP_PARTS)
            for f in sorted(fs):
                if f.endswith((".pyc", ".bak")) or ".bak" in f:
                    continue
                out.append(os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, "/"))
    for f in INCLUDE_FILES:
        if os.path.isfile(os.path.join(ROOT, f)):
            out.append(f)
    return sorted(set(out))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", "LNM_B7_portable.zip"))
    ap.add_argument("--root-name", default="LNM_B7")
    a = ap.parse_args(argv)
    files = collect()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    sums = []
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in files:
            data = open(os.path.join(ROOT, rel), "rb").read()
            sums.append("%s  %s" % (hashlib.sha256(data).hexdigest(), rel))
            zi = zipfile.ZipInfo(a.root_name + "/" + rel, date_time=(2026, 12, 14, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, data)
        z.writestr(a.root_name + "/SHA256SUMS.txt", "\n".join(sums) + "\n")
    print("Da tao %s (%d tep). KHONG phai installer; can Python 3.9+ tren may dich." % (a.out, len(files)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
