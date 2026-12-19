"""LNM B7.5 - tu kiem tra run_lnm.bat tren WINDOWS THAT bang Python gia ("stub") - KHONG can Python that, KHONG cai gi, KHONG mang.
Chay:  py -3.14 tools\\b7_5_launcher_selftest.py [--bat DUONG_DAN\\run_lnm.bat] [--out THU_MUC_KET_QUA]
Cach lam: tao thu muc tam MOI co py.cmd / python.cmd gia lap (ghi lai moi lan goi), chay cmd.exe that voi PATH rut gon (chi trong tien trinh con;
KHONG doi PATH he thong), kiem tra ban chon Python cua run_lnm.bat theo 11 kich ban. Ket qua: PASS/FAIL tung kich ban + nhat ky goi.
Chi chay tren Windows; tren he khac script thoat ma 2 ("NOT TESTED"). Chi dung thu vien chuan."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

PY_STUB = r"""@echo off
setlocal EnableDelayedExpansion
>>"%LNM_STUB_LOG%" echo py %*
set "A1=%~1"
set "V=!A1:~1!"
if "!A1!"=="-3" ( >>"%LNM_STUB_LOG%" echo BARE_PY_3_USED& exit /b 0 )
if "!A1:~0,1!"=="-" goto ver
exit /b 9009
:ver
set "FOUND="
for %%X in (%LNM_FAKE_PY%) do if "%%X"=="!V!" set "FOUND=1"
if not defined FOUND exit /b 103
if "%~2"=="-c" exit /b 0
if "%~2"=="-m" ( echo FAKE_PY_RUN version=!V! & exit /b 0 )
exit /b 0
"""
PYTHON_STUB = r"""@echo off
setlocal EnableDelayedExpansion
>>"%LNM_STUB_LOG%" echo python %*
for /f "tokens=2 delims=." %%M in ("%LNM_FAKE_PYTHON%") do set "MINOR=%%M"
if "%~1"=="-c" goto check
if "%~1"=="-m" ( echo FAKE_PYTHON_RUN version=%LNM_FAKE_PYTHON% & exit /b 0 )
exit /b 0
:check
echo %* | findstr /c:"version_info >=" >nul
if not errorlevel 1 goto minimum
echo %* | findstr /c:"(3,!MINOR!)" >nul
if errorlevel 1 exit /b 1
exit /b 0
:minimum
if !MINOR! GEQ 9 exit /b 0
exit /b 1
"""
# (ten, py da cai, python tren PATH, ky vong: ("run", chuoi in ra) hoac ("none",))
SCENARIOS = [
    ("S1 co 3.13 va 3.12 -> chon 3.13", ["3.13", "3.12"], None, ("run", "FAKE_PY_RUN version=3.13")),
    ("S2 nhieu ban 3.9 3.12 3.14 3.15 -> chon 3.12 (bo qua 3.14/3.15)", ["3.9", "3.12", "3.14", "3.15"], None, ("run", "FAKE_PY_RUN version=3.12")),
    ("S3 chi 3.14 va 3.15 (may pilot) -> chon 3.14", ["3.14", "3.15"], None, ("run", "FAKE_PY_RUN version=3.14")),
    ("S4 chi 3.9 -> chon 3.9", ["3.9"], None, ("run", "FAKE_PY_RUN version=3.9")),
    ("S5 3.11 va 3.9 -> chon 3.11", ["3.11", "3.9"], None, ("run", "FAKE_PY_RUN version=3.11")),
    ("S6 khong co py; python=3.12 -> dung python", None, "3.12", ("run", "FAKE_PYTHON_RUN version=3.12")),
    ("S7 khong co py; python=3.14 -> dung python", None, "3.14", ("run", "FAKE_PYTHON_RUN version=3.14")),
    ("S8 khong co py; python=3.10 (ngoai ma tran) -> ma 3", None, "3.10", ("none",)),
    ("S9 khong co py, khong co python -> ma 3", None, None, ("none",)),
    ("S10 py co 3.13 va python=3.12 -> uu tien py -3.13", ["3.13"], "3.12", ("run", "FAKE_PY_RUN version=3.13")),
    ("S11 chi 3.15 -> khong tim thay, ma 3", ["3.15"], "3.15", ("none",)),
]
BANNED_IN_LOG = ("install", "winget", "pip ", "curl", "download")


def evaluate(expect, rc, out, log):
    """Tra ve (PASS|FAIL, ly do). Thuan tuy, kiem thu duoc tren Linux."""
    probs = []
    if "BARE_PY_3_USED" in log or any(l.strip().startswith("py -3 ") or l.strip() == "py -3" for l in log.splitlines()):
        probs.append("run_lnm.bat da goi 'py -3' khong chi dinh phien ban")
    if any(w in log.lower() for w in BANNED_IN_LOG):
        probs.append("co lenh cai/tai trong nhat ky goi")
    if expect[0] == "run":
        if expect[1] not in out:
            probs.append("khong thay %r trong dau ra" % expect[1])
        if rc != 0:
            probs.append("ma thoat %s (can 0)" % rc)
    else:
        if rc != 3:
            probs.append("ma thoat %s (can 3)" % rc)
        if "Khong tim thay Python" not in out:
            probs.append("thieu thong bao 'Khong tim thay Python'")
        if "FAKE_PY_RUN" in out or "FAKE_PYTHON_RUN" in out:
            probs.append("van khoi chay ung dung")
    return ("FAIL", "; ".join(probs)) if probs else ("PASS", "")


def run_scenario(bat_copy, stubdir, workdir, name, py, python, expect):
    log = os.path.join(workdir, "calls.log")
    open(log, "w").close()
    env = {"SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"), "LOCALAPPDATA": workdir, "TEMP": workdir, "TMP": workdir,
           "PATH": stubdir + os.pathsep + os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32"),
           "LNM_NONINTERACTIVE": "1", "LNM_NO_BROWSER": "1", "LNM_STUB_LOG": log,
           "LNM_FAKE_PY": " ".join(py or []), "LNM_FAKE_PYTHON": python or ""}
    if py is None:
        env["LNM_NO_PY"] = "1"
    cmd = [os.path.join(env["SystemRoot"], "System32", "cmd.exe"), "/c", bat_copy]
    r = subprocess.run(cmd, cwd=os.path.dirname(bat_copy), env=env, capture_output=True, text=True, timeout=60)
    out = (r.stdout or "") + (r.stderr or "")
    lg = open(log, encoding="utf-8", errors="replace").read()
    status, why = evaluate(expect, r.returncode, out, lg)
    return {"scenario": name, "status": status, "why": why, "rc": r.returncode, "output": out.strip()[-600:], "calls": lg.strip().splitlines()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--bat", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run_lnm.bat"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    if os.name != "nt":
        print("NOT TESTED: can Windows that (cmd.exe).")
        return 2
    if not os.path.isfile(a.bat):
        print("Khong thay", a.bat)
        return 2
    base = a.out or os.path.join(os.path.expanduser("~"), "LNM_B7_5_Selftest", time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(base, exist_ok=False)
    results = []
    for i, (name, py, python, expect) in enumerate(SCENARIOS, 1):
        work = os.path.join(base, "s%02d" % i)
        stubdir = os.path.join(work, "bin")
        os.makedirs(stubdir)
        if py is not None:
            open(os.path.join(stubdir, "py.cmd"), "w", newline="\r\n").write(PY_STUB)
        if python is not None:
            open(os.path.join(stubdir, "python.cmd"), "w", newline="\r\n").write(PYTHON_STUB)
        bat_copy = os.path.join(work, "run_lnm.bat")
        open(bat_copy, "wb").write(open(a.bat, "rb").read())
        r = run_scenario(bat_copy, stubdir, work, name, py, python, expect)
        results.append(r)
        print("[%s] %s%s" % (r["status"], name, "" if r["status"] == "PASS" else "  <-- " + r["why"]))
    summary = {"bat": a.bat, "python": sys.version.split()[0], "pass": sum(r["status"] == "PASS" for r in results), "total": len(results), "results": results}
    json.dump(summary, open(os.path.join(base, "selftest.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("TONG: %d/%d PASS. Ket qua: %s" % (summary["pass"], summary["total"], base))
    return 0 if summary["pass"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
