"""B7.4 - thu thap bang chung Windows Pilot (CHI DO/GHI; khong sua ung dung, khong doi cau hinh Windows/bao mat, chi localhost, khong Admin).
Che do:
  (mac dinh)  1) truy vet hash B7.3 (cac thu muc giai nen pilot)  2) bang chung W11 (lenh chi doc)  3) lap N lan TestShutdown + dong ung dung that + kiem tra cong
  --w13       chay giao dien Demo/Fixture de nguoi dung kiem tra thu cong 10 man hinh; chep anh chup MOI (tao trong luc kiem tra) vao thu muc ket qua
Ket qua: %USERPROFILE%\\LNM_B7_4\\<thoi gian>\\ (summary.json, console.txt, iter_NN_*.txt, ...). Chi dung thu vien chuan.
"""
import argparse
import datetime
import glob
import hashlib
import importlib.util
import json
import locale
import re
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

EXPECTED_SERVER_SHA = "09c12bd84196b5db562b5f28f10ab6bc4ff56784adb63d3af34abbc4491c23c9"      # lnm_ui/server.py trong LNM_B7_3_portable.zip
EXPECTED_ZIP_SHA = "dc884050db825038362d7da1ece80542875ac00ed0986852e9a1deeb9a0b8bb6"
TEST_ID = "tests/test_ui.py::TestShutdown::test_thoat_ung_dung"
UP = os.environ.get("USERPROFILE") or os.path.expanduser("~")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")


class Tee:
    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8")
        self.o = sys.__stdout__
        try:
            self.o.reconfigure(errors="replace")           # duong dan tieng Viet khong lam chet script tren console cu
        except Exception:                                  # noqa: BLE001
            pass

    def write(self, t):
        self.o.write(t)
        self.f.write(t)

    def flush(self):
        self.o.flush()
        self.f.flush()


def find_roots():
    """Moi thu muc ung dung (co run_lnm.bat + lnm_ui/server.py) trong cac thu muc pilot B7.3; kem hash server.py va script do."""
    out = []
    if os.environ.get("LNM_ROOT"):
        out.append(os.environ["LNM_ROOT"])
    for pat in ("LNM_B7_3_Pilot",):
        for h in glob.glob(os.path.join(UP, pat, "run_*", "**", "run_lnm.bat"), recursive=True):
            out.append(os.path.dirname(h))
    res = []
    for r in sorted(set(out), key=lambda p: os.path.getmtime(p), reverse=True):
        s = os.path.join(r, "lnm_ui", "server.py")
        if not os.path.isfile(s):
            continue
        rp = os.path.join(r, "tools", "b7_2_repro.py")
        res.append({"root": r, "server_py_sha256": sha(s), "match_expected": sha(s) == EXPECTED_SERVER_SHA,
                    "b7_2_repro_sha256": sha(rp) if os.path.isfile(rp) else None, "mtime": datetime.datetime.fromtimestamp(os.path.getmtime(r)).isoformat(timespec="seconds")})
    return res


def sh(cmd, out_dir, name, timeout=60):
    """Chay lenh chi doc, luu dau ra tho."""
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        txt = r.stdout.decode(locale.getpreferredencoding(False), errors="replace") + (("\n[stderr]\n" + r.stderr.decode(locale.getpreferredencoding(False), errors="replace")) if r.stderr else "")
        rc = r.returncode
    except Exception as e:                                   # noqa: BLE001
        txt, rc = "NOT AVAILABLE (%s)" % type(e).__name__, None
    with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
        f.write("# lenh: %s\n# rc: %s\n%s" % (" ".join(cmd), rc, txt))
    return rc, txt


def w11(out_dir):
    d = {}
    if os.name != "nt":
        return {"status": "NOT AVAILABLE (khong phai Windows)"}
    d["whoami_user_rc"], d["whoami_user"] = sh(["whoami", "/user", "/fo", "csv", "/nh"], out_dir, "w11_whoami_user.txt")
    d["groups_rc"], groups = sh(["whoami", "/groups", "/fo", "csv", "/nh"], out_dir, "w11_whoami_groups.txt")
    d["localgroup_rc"], lg = sh(["net", "localgroup", "Administrators"], out_dir, "w11_net_localgroup_administrators.txt")
    sh(["whoami", "/priv", "/fo", "csv", "/nh"], out_dir, "w11_whoami_priv.txt")
    ps = "$p=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent()); 'IsElevated(Administrator role enabled)=' + $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)"
    d["elevated_rc"], el = sh(["powershell.exe", "-NoProfile", "-Command", ps], out_dir, "w11_is_elevated.txt")
    d["is_elevated"] = "=True" in el
    adm_line = [l for l in groups.splitlines() if "S-1-5-32-544" in l]
    d["administrators_sid_line"] = adm_line[0].strip() if adm_line else None
    if adm_line:
        low = adm_line[0].lower()
        d["administrators_sid_state"] = "DENY-ONLY" if "deny only" in low else ("ENABLED" if "enabled group" in low else "OTHER")
    else:
        d["administrators_sid_state"] = "ABSENT"
    d["s_1_5_114_present"] = "S-1-5-114" in groups               # "Local account and member of Administrators group"
    me = os.environ.get("USERNAME", "")
    d["username"] = me
    d["listed_in_local_administrators"] = bool(me) and any(me.lower() == l.strip().lower() or l.strip().lower().endswith("\\" + me.lower()) for l in lg.splitlines())
    # ket luan co can cu
    if d["is_elevated"]:
        d["conclusion"] = "FAIL: phien dang nang quyen"
    elif d["administrators_sid_state"] == "ABSENT" and not d["listed_in_local_administrators"]:
        d["conclusion"] = "STANDARD USER duoc chung minh (khong co SID Administrators trong token, khong nam trong nhom Administrators cuc bo)"
    elif d["administrators_sid_state"] == "DENY-ONLY" or d["listed_in_local_administrators"]:
        d["conclusion"] = "KHONG phai Standard User: tai khoan thuoc nhom Administrators, phien chay KHONG nang quyen (token loc UAC). Ung dung chay duoc khi khong nang quyen; Standard User that CHUA duoc chung minh"
    else:
        d["conclusion"] = "INCONCLUSIVE"
    return d


def load_mod(root, rel, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(root, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def free_port(start=18765):
    for p in range(start, start + 50):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p))
            s.close()
            return p
        except OSError:
            s.close()
    return 0


def wait_up(port, proc, timeout=25):
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=1).read()
            return True
        except Exception:                                   # noqa: BLE001
            time.sleep(0.2)
    return False


def find_pytest_python():
    """Python co pytest: uu tien venv da co cua pilot (.venv_* trong thu muc work), sau do Python dang chay. KHONG cai dat gi them."""
    cands = []
    if os.name == "nt":
        cands += sorted(glob.glob(os.path.join(UP, "LNM_B7_3_Pilot", "run_*", "work", ".venv_*", "Scripts", "python.exe")), key=os.path.getmtime, reverse=True)
    else:
        cands += sorted(glob.glob(os.path.join(UP, "LNM_B7_3_Pilot", "run_*", "work", ".venv_*", "bin", "python")), key=os.path.getmtime, reverse=True)
    cands.append(sys.executable)
    for c in cands:
        try:
            r = subprocess.run([c, "-c", "import pytest,sys;print(sys.version.split()[0], pytest.__version__)"], capture_output=True, timeout=60)
            if r.returncode == 0:
                return c, r.stdout.decode("utf-8", errors="replace").strip()
        except Exception:                                    # noqa: BLE001
            pass
    return None, None


def one_iteration(i, root, out_dir, pc, pyt):
    r = {"n": i, "start": now()}
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    # (a) TestShutdown trong mot tien trinh pytest rieng
    t0 = time.time()
    try:
        p = subprocess.run([pyt, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", TEST_ID], cwd=root, env=env, capture_output=True, timeout=180)
        txt = p.stdout.decode("utf-8", errors="replace") + p.stderr.decode("utf-8", errors="replace")
        r["pytest_rc"] = p.returncode
    except subprocess.TimeoutExpired as e:
        txt, r["pytest_rc"] = "TIMEOUT 180s\n" + (e.stdout or b"").decode("utf-8", errors="replace"), None
    with open(os.path.join(out_dir, "iter_%02d_pytest.txt" % i), "w", encoding="utf-8") as f:
        f.write(txt)
    last = [l for l in txt.splitlines() if (" passed" in l or " failed" in l or " error" in l)]
    r["pytest_summary"] = last[-1].strip() if last else "(khong co dong tong ket)"
    conn_err = ("ConnectionAbortedError" in txt) or ("ConnectionResetError" in txt) or ("WinError 1005" in txt)
    if "No module named pytest" in txt:
        r["test_result"] = "INCONCLUSIVE (loi cong cu: khong co pytest)"
    elif r["pytest_rc"] == 0 and re.search(r"(^|\s)1 passed", txt):
        r["test_result"] = "PASS"
    elif r["pytest_rc"] is None:
        r["test_result"] = "INCONCLUSIVE (tool timeout)"
    elif r["pytest_rc"] == 1 and re.search(r"(^|\s)1 failed", txt):
        r["test_result"] = "FAIL (ngat ket noi: %s)" % ("co" if conn_err else "khong")
    else:
        r["test_result"] = "INCONCLUSIVE (rc=%s)" % r["pytest_rc"]
    r["pytest_seconds"] = round(time.time() - t0, 1)
    # (b) ung dung that: khoi dong, dong bang --shutdown-only, kiem tra ma thoat + cong (bind that)
    port = free_port()
    r["app_port"] = port
    data = os.path.join(out_dir, "data_%02d" % i)
    proc = subprocess.Popen([sys.executable, "-m", "lnm_ui", "--data-dir", data, "--port", str(port)], cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        if not wait_up(port, proc):
            r["app"] = "INCONCLUSIVE (ung dung khong len)"
        else:
            sd = os.path.join(out_dir, "iter_%02d_shutdown.json" % i)
            q = subprocess.run([sys.executable, os.path.join(root, "tools", "b7_e2e_smoke.py"), "--url", "http://127.0.0.1:%d" % port, "--shutdown-only", "--out", sd], cwd=root, env=env, capture_output=True, timeout=60)
            r["shutdown_cmd_rc"] = q.returncode
            try:
                r["app_exit_code"] = proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                r["app_exit_code"] = None
            r["app"] = "PASS" if (q.returncode == 0 and r["app_exit_code"] == 0) else "FAIL"
    finally:
        if proc.poll() is None:                              # chi tien trinh do chinh script nay tao ra
            proc.kill()
            proc.wait(10)
            r["app"] = "FAIL (phai buoc dung tien trinh)"
        try:
            out = proc.stdout.read().decode("utf-8", errors="replace")
        except Exception:                                    # noqa: BLE001
            out = ""
        with open(os.path.join(out_dir, "iter_%02d_app.txt" % i), "w", encoding="utf-8") as f:
            f.write(out)
    time.sleep(0.3)
    pst = pc.check(port) if port else {"state": "ERROR", "detail": "khong co cong"}
    r["port_after"] = pst["state"]
    r["end"] = now()
    r["clean"] = (r.get("app") == "PASS") and r["port_after"] == "FREE"
    return r


def run_checks(a, out_dir, roots):
    sel = None
    for x in roots:
        if x["match_expected"]:
            sel = x
            break
    summary = {"script_sha256": sha(os.path.abspath(__file__)), "argv": sys.argv, "python": sys.version.split()[0], "platform": sys.platform,
               "expected_zip_sha256": EXPECTED_ZIP_SHA, "expected_server_py_sha256": EXPECTED_SERVER_SHA, "roots_found": roots}
    print("Script sha256:", summary["script_sha256"])
    print("Cac thu muc ung dung tim thay (hash server.py doi chieu voi goi B7.3):")
    for x in roots:
        print("  %s  server.py=%s %s" % (x["root"], x["server_py_sha256"], "KHOP" if x["match_expected"] else "KHONG KHOP"))
    if not sel:
        summary["error"] = "NOT VERIFIED: khong co thu muc nao co server.py khop goi B7.3"
        print(summary["error"])
        return summary
    root = sel["root"]
    summary["root_used"] = root
    print("Dung:", root)
    pc = load_mod(root, "tools/b7_port_check.py", "b7_port_check")
    summary["w11"] = w11(out_dir)
    print("W11:", summary["w11"].get("conclusion"))
    pyt, pyt_info = find_pytest_python()
    summary["pytest_python"] = {"path": pyt, "version": pyt_info}
    print("Python co pytest:", pyt, pyt_info)
    if not pyt:
        summary["error"] = "INCONCLUSIVE: khong tim thay Python co pytest (khong cai dat them). Dung."
        print(summary["error"])
        return summary
    its = []
    bad_streak = 0
    for i in range(1, a.n + 1):
        r = one_iteration(i, root, out_dir, pc, pyt)
        its.append(r)
        print("[%02d/%d] test=%s | app=%s exit=%s | cong=%s | %.1fs" % (i, a.n, r["test_result"], r.get("app"), r.get("app_exit_code"), r["port_after"], r["pytest_seconds"]))
        summary["iterations"] = its
        if not r["clean"]:
            bad_streak += 1
        else:
            bad_streak = 0
        # dung neu co dau hieu bat thuong anh huong he thong: cong con bi chiem / tien trinh con ton tai
        if r["test_result"].startswith("INCONCLUSIVE (loi cong cu"):
            summary["stopped_early"] = "Dung o lan %d: loi cong cu (khong co pytest)" % i
            print(summary["stopped_early"])
            break
        if r["port_after"] != "FREE" or "buoc dung" in str(r.get("app")):
            summary["stopped_early"] = "Dung o lan %d: cong con bi chiem hoac phai buoc dung tien trinh (giu nguyen log)" % i
            print(summary["stopped_early"])
            break
        if bad_streak >= 3:
            summary["stopped_early"] = "Dung o lan %d: 3 lan lien tiep khong sach (giu nguyen log)" % i
            print(summary["stopped_early"])
            break
    c = {}
    for r in its:
        k = r["test_result"].split(" ")[0]
        c[k] = c.get(k, 0) + 1
    summary["totals"] = {"runs": len(its), "test_results": c, "app_shutdown_pass": sum(1 for r in its if r.get("app") == "PASS"), "port_free_after": sum(1 for r in its if r["port_after"] == "FREE")}
    print("TONG:", summary["totals"])
    return summary


def copy_repro(out_dir):
    """Sao chep (khong di chuyen) thu muc ket qua B7.2 de bo sung JSON goc; ghi hash."""
    src = os.path.join(UP, "LNM_B7_2_Repro")
    info = []
    if os.path.isdir(src):
        dst = os.path.join(out_dir, "LNM_B7_2_Repro_copy")
        shutil.copytree(src, dst)
        for dp, _, fs in os.walk(dst):
            for f in sorted(fs):
                p = os.path.join(dp, f)
                info.append({"file": os.path.relpath(p, dst), "sha256": sha(p), "bytes": os.path.getsize(p)})
    return info


def w13(a, out_dir, roots):
    sel = next((x for x in roots if x["match_expected"]), None)
    if not sel:
        print("NOT VERIFIED: khong co thu muc nao khop hash B7.3; dung.")
        return {"error": "no matching root"}
    root = sel["root"]
    port = free_port()
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    data = os.path.join(out_dir, "w13_data")
    t_start = time.time()
    shots_dirs = [os.path.join(UP, "Pictures", "Screenshots")] + glob.glob(os.path.join(UP, "OneDrive*", "Pictures", "Screenshots")) + glob.glob(os.path.join(UP, "OneDrive*", "*", "Screenshots"))
    print("\n=== W13: KIEM TRA 10 MAN HINH (Demo/Fixture, localhost) ===")
    proc = subprocess.Popen([sys.executable, "-m", "lnm_ui", "--data-dir", data, "--port", str(port), "--open"], cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if not wait_up(port, proc):
        print("Ung dung khong len."); return {"error": "app not up"}
    print("Trinh duyet mo http://127.0.0.1:%d/ . Phong to cua so trinh duyet cho day man hinh (de anh chup chi chua giao dien)." % port)
    print("""Lam lan luot, MOI man hinh bam Windows+PrintScreen (anh tu luu vao Pictures\\Screenshots):
  1 Tong quan  2 Subnet (bam 'Chon fixture nay' mot fixture roi chup)  3 Chay quy trinh (bam chay, doi xong roi chup)
  4 Discovery  5 Link Speed  6 Topology  7 Canh bao  8 Bao cao (thu bam xuat bao cao)  9 Lich su  10 Cai dat (chup, doc muc 'Che do van hanh')
Xong: o Cai dat bam 'Thoat ung dung'. Script se tu ket thuc.""")
    try:
        proc.wait()
    except KeyboardInterrupt:
        print("Ctrl+C: dong ung dung...")
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
    r = {"root": root, "port": port, "app_exit_code": proc.returncode, "start": datetime.datetime.fromtimestamp(t_start).astimezone().isoformat(timespec="seconds"), "end": now()}
    pc = load_mod(root, "tools/b7_port_check.py", "b7_port_check")
    r["port_after"] = pc.check(port)["state"]
    try:
        r["app_output_tail"] = proc.stdout.read().decode("utf-8", errors="replace")[-1500:]
    except Exception:                                        # noqa: BLE001
        pass
    sdir = os.path.join(out_dir, "w13_screens")
    os.makedirs(sdir, exist_ok=True)
    copied = []
    for d in shots_dirs:
        for f in glob.glob(os.path.join(d, "*.png")):
            if os.path.getmtime(f) >= t_start - 1:
                dst = os.path.join(sdir, os.path.basename(f))
                shutil.copy2(f, dst)               # SAO CHEP, khong di chuyen/xoa anh goc
                copied.append({"file": os.path.basename(f), "mtime": datetime.datetime.fromtimestamp(os.path.getmtime(f)).astimezone().isoformat(timespec="seconds"), "sha256": sha(dst)})
    r["screens_copied"] = sorted(copied, key=lambda x: x["mtime"])
    print("Da sao chep %d anh chup (tao trong luc kiem tra) vao %s ; cong sau khi thoat: %s ; ma thoat ung dung: %s" % (len(copied), sdir, r["port_after"], r["app_exit_code"]))
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--w13", action="store_true")
    a = ap.parse_args()
    out_dir = os.path.join(UP, "LNM_B7_4", time.strftime("%Y%m%d_%H%M%S") + ("_w13" if a.w13 else ""))
    os.makedirs(out_dir, exist_ok=True)
    tee = Tee(os.path.join(out_dir, "console.txt"))
    sys.stdout = tee
    try:
        print("Thu muc ket qua:", out_dir)
        print("Bat dau:", now())
        roots = find_roots()
        summary = w13(a, out_dir, roots) if a.w13 else run_checks(a, out_dir, roots)
        if not a.w13:
            summary["b7_2_repro_copy"] = copy_repro(out_dir)
        summary["finished"] = now()
        with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
        print("Ket thuc:", now(), "\nTep tong hop:", os.path.join(out_dir, "summary.json"))
    finally:
        sys.stdout = tee.o
        tee.f.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
