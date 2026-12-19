"""LNM B7.1/B7.5 - phan loai ket qua pytest da ghi ra tep. Chi thu vien chuan.
CHINH SACH W03 (B7.5, Technical Lead da duyet): dung BON test GET traversal, nhan dang bang ID chinh xac (khong khop tien to/mau), bi bo loc/AV tren loopback
cat ket noi phia may khach tren may Windows pilot (xem B7_WINDOWS_PILOT_FINAL_REPORT.md, B7_3_TECHNICAL_REVIEW.md, B7_5_TECHNICAL_REPORT.md) duoc xep
'INCONCLUSIVE - ENVIRONMENT INTERFERENCE SUSPECTED' CHI KHI: (1) ID test nam trong KNOWN_ENV, VA (2) khoi loi cua chinh test do chua CHU KY rieng cua test do
(ENV_SIGNATURES), VA (3) test do co dong FAILED. Moi that bai khac, hoac cung ID nhung chu ky khac -> FAIL. Loi 10053/10054 o test khac -> FAIL.
Khong sua test, khong doi chuoi thu, khong doi ket qua pytest goc: khoa 'raw' luon la so lieu dem nguyen ban cua pytest; khoa 'classified' la ket qua sau danh gia.
In JSON: {raw:{passed,failed,skipped,summary_line}, classified:{verdict,env_interference,real_failures,policy}, + cac khoa cu passed/failed/skipped/env_interference/real_failures/verdict}.
verdict: PASS|FAIL|INCONCLUSIVE_ENV|UNKNOWN. Ma thoat: 0 PASS, 1 FAIL, 3 INCONCLUSIVE_ENV, 2 UNKNOWN."""
import json
import re
import sys

POLICY = "B7.5-W03-GET-traversal-4-tests"
KNOWN_ENV = (
    "tests/test_b6_security_review.py::test_tai_ve_qua_http_khong_thoat[export-x/../../../etc/passwd]",
    "tests/test_ui.py::TestSecurity::test_tai_ve_chong_duyet_thu_muc[../../etc/passwd]",
    "tests/test_b7_3_post_reject.py::test_GET_khong_doi_hanh_vi[/api/download?path=export-x/../../../etc/passwd-ok1]",
    "tests/test_b7_3_post_reject.py::test_GET_khong_doi_hanh_vi[/api/download?path=../../etc/hosts-ok2]",
)
CONN_MARKERS = ("ConnectionAbortedError", "WinError 10053", "ConnectionResetError", "WinError 10054")
# Phuong an chu ky cua tung test: moi phuong an la mot bo chuoi PHAI XUAT HIEN DU TAT CA trong khoi loi cua chinh test; chi can mot phuong an dung.
# ok2 (etc/hosts): may khach doc ra phan hoi RONG (loi ngat ket noi bi nuot trong _read_all) nen khong co chu 'WinError'; chu ky yeu hon -> xem B7_5_TECHNICAL_REPORT.md muc 2.
_CONN_ALTS = tuple((m,) for m in CONN_MARKERS)
ENV_SIGNATURES = {
    KNOWN_ENV[0]: _CONN_ALTS,
    KNOWN_ENV[1]: _CONN_ALTS,
    KNOWN_ENV[2]: _CONN_ALTS,
    KNOWN_ENV[3]: _CONN_ALTS + (("AssertionError: assert (None in (400, 404))", "_status(b'')"),),
}
assert set(ENV_SIGNATURES) == set(KNOWN_ENV) and len(KNOWN_ENV) == 4


def _split_sections(text):
    """Tach khoi loi theo tieu de pytest '___ ten ___' (chap nhan ca dang rut gon '_ ten _'); bo qua dong ngan cach '_ _ _ _' khong co chu/so."""
    sections, cur, buf = {}, None, []
    for line in text.split("\n"):
        m = re.match(r"^_+ (.+?) _+$", line)
        if m and re.search(r"[A-Za-z0-9]", m.group(1)):
            if cur is not None:
                sections[cur] = "\n".join(buf)
            cur, buf = m.group(1).strip(), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        sections[cur] = "\n".join(buf)
    return sections


def _signature_ok(tid, body):
    return any(all(s in body for s in alt) for alt in ENV_SIGNATURES.get(tid, ()))


def _unknown():
    return {"raw": {"passed": None, "failed": None, "skipped": None, "summary_line": None},
            "classified": {"verdict": "UNKNOWN", "env_interference": [], "real_failures": [], "policy": POLICY},
            "passed": None, "failed": None, "skipped": None, "env_interference": [], "real_failures": [], "verdict": "UNKNOWN"}


def classify(text):
    text = text.replace("\r", "")
    failed = re.findall(r"^FAILED (\S+?\]|\S+)(?: - .*)?$", text, re.M)
    m = re.search(r"(?:(\d+) failed, )?(\d+) passed(?:, (\d+) skipped)?[^\n]* in [\d.]+s", text)
    if not m:
        m2 = re.search(r"(\d+) failed[^\n]* in [\d.]+s", text)
        if not m2:
            return _unknown()
    passed = int(m.group(2)) if m else 0
    skipped = int(m.group(3) or 0) if m else 0
    nfailed = int(m.group(1) or 0) if m else len(failed)
    summary_line = (m or m2).group(0).strip()
    sections = _split_sections(text)

    def section_for(tid):
        short = tid.split("::", 1)[1] if "::" in tid else tid
        short = short.replace("TestSecurity::", "TestSecurity.")
        return sections.get(short, "")                 # khop CHINH XAC tieu de; khong khop duoi/tien to

    env, real = [], []
    for tid in failed:
        if tid in KNOWN_ENV and _signature_ok(tid, section_for(tid)):
            env.append(tid)
        else:
            real.append(tid)
    if nfailed != len(failed):
        real.append("(so that bai %d khong khop so dong FAILED %d)" % (nfailed, len(failed)))
    # B7.7: test etc/hosts chi khop dau hieu "phan hoi rong" (khong co loi ket noi) -> bang chung yeu, can xac minh them.
    weak = [t for t in env if t == KNOWN_ENV[3] and not any(c in section_for(t) for c in CONN_MARKERS)]
    verdict = "FAIL" if real else ("INCONCLUSIVE_ENV" if env else "PASS")
    return {"raw": {"passed": passed, "failed": nfailed, "skipped": skipped, "summary_line": summary_line},
            "classified": {"verdict": verdict, "env_interference": env, "real_failures": real, "policy": POLICY,
                           "needs_verification": weak},
            "passed": passed, "failed": nfailed, "skipped": skipped, "env_interference": env, "real_failures": real, "verdict": verdict}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(json.dumps(_unknown()))
        return 2
    try:
        text = open(argv[0], encoding="utf-8-sig", errors="replace").read()
    except OSError:
        print(json.dumps(_unknown()))
        return 2
    r = classify(text)
    print(json.dumps(r))
    return {"PASS": 0, "FAIL": 1, "INCONCLUSIVE_ENV": 3}.get(r["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
