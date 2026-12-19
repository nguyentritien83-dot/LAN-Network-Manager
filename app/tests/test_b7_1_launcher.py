"""B7.1 - bo chay pilot B7.1 (phat hanh rieng, ngoai goi): moi tep 'can thiet' phai co trong goi B7.1 va SHA256 khop goi."""
import hashlib
import os
import re
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, "dist", "LNM_B7_1_portable.zip")
PS1 = os.path.join(os.path.dirname(ROOT), "pilot_launcher", "START_B7_1_WINDOWS_PILOT.ps1")
pytestmark = pytest.mark.skipif(not (os.path.isfile(ZIP) and os.path.isfile(PS1)), reason="khong co goi/launcher B7.1 (vd. chay tu goi giai nen)")


def test_moi_tep_can_thiet_co_trong_goi_B7_1_va_sha_khop():
    t = open(PS1, encoding="utf-8-sig").read()
    m = re.search(r"\$needed = @\((.*?)\)\s*\n\s*\$missing", t, re.S)
    needed = re.findall(r'"([^"]+)"', m.group(1))
    assert "tools\\b7_port_check.py" in needed and "tools\\b7_classify_pytest.py" in needed
    names = {n.split("/", 1)[1] for n in zipfile.ZipFile(ZIP).namelist() if "/" in n}
    assert not [n for n in needed if n.replace("\\", "/") not in names]
    sha = re.search(r'\$ExpectedSha256 = "([0-9a-f]{64})"', t).group(1)
    assert sha == hashlib.sha256(open(ZIP, "rb").read()).hexdigest()
    assert "LNM_B7_1_portable" in t and "LNM_B7_portable" not in t.replace("LNM_B7_1_portable", "")
