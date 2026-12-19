"""B7 - kiem tra tinh bo chay pilot: moi file 'can thiet' no doi hoi phai CO trong goi da phat hanh (loi that: lnm\\__init__.py khong ton tai vi lnm la namespace package)."""
import os
import re
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, "dist", "LNM_B7_portable.zip")
PS1 = os.path.join(ROOT, "tools", "START_B7_WINDOWS_PILOT.ps1")


@pytest.mark.skipif(not os.path.isfile(ZIP), reason="khong co dist/LNM_B7_portable.zip (vd. dang chay tu goi giai nen)")
def test_moi_file_can_thiet_cua_launcher_co_trong_goi_B7():
    t = open(PS1, encoding="utf-8-sig").read()
    m = re.search(r"\$needed = @\((.*?)\)\s*\n\s*\$missing", t, re.S)
    assert m, "khong doc duoc danh sach $needed"
    needed = re.findall(r'"([^"]+)"', m.group(1))
    assert len(needed) >= 8
    names = {n.split("/", 1)[1] for n in zipfile.ZipFile(ZIP).namelist() if "/" in n}
    missing = [n for n in needed if n.replace("\\", "/") not in names]
    assert not missing, missing
