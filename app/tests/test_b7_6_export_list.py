"""BL-01: moi duong dan tep vua xuat phai nam tren mot dong rieng."""
import os

APP_JS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lnm_ui", "static", "app.js")


def test_moi_tep_xuat_nam_trong_khoi_rieng():
    with open(APP_JS, encoding="utf-8") as f:
        js = f.read()
    assert '...r.files.map(f => h("div", {}, dl(f)))' in js
