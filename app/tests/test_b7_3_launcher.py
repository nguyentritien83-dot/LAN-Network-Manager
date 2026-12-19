"""B7.3 - bo chay pilot B7.3 (ngoai goi): moi tep can thiet co trong goi B7.3 va SHA256 khop goi."""
import hashlib
import os
import re
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, "dist", "LNM_B7_3_portable.zip")
PS1 = os.path.join(os.path.dirname(ROOT), "pilot_launcher", "START_B7_3_WINDOWS_PILOT.ps1")
pytestmark = pytest.mark.skipif(not (os.path.isfile(ZIP) and os.path.isfile(PS1)), reason="khong co goi/launcher B7.3")


def test_moi_tep_can_thiet_co_trong_goi_B7_3_va_sha_khop():
    t = open(PS1, encoding="utf-8-sig").read()
    needed = re.findall(r'"([^"]+)"', re.search(r"\$needed = @\((.*?)\)\s*\n\s*\$missing", t, re.S).group(1))
    assert "tools\\b7_2_repro.py" in needed and "tests\\test_b7_3_post_reject.py" in needed
    names = {n.split("/", 1)[1] for n in zipfile.ZipFile(ZIP).namelist() if "/" in n}
    assert not [n for n in needed if n.replace("\\", "/") not in names]
    assert re.search(r'\$ExpectedSha256 = "([0-9a-f]{64})"', t).group(1) == hashlib.sha256(open(ZIP, "rb").read()).hexdigest()
    assert "LNM_B7_3_portable" in t and "LNM_B7_1_portable" not in t
