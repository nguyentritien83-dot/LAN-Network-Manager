"""B7.5 - run_lnm.bat: chon Python thuoc ma tran da kiem chung (3.13 > 3.12 > 3.11 > 3.9 > 3.14; 3.14 them o B7.7), KHONG 'py -3', khong tu cai/tai.
Tren Linux khong co cmd.exe: (1) kiem tra TINH tep .bat; (2) chay CHINH tep .bat qua mot TRINH MO PHONG tap con lenh cmd (chi du cho cac lenh run_lnm.bat dung;
KHONG thay the cmd.exe that - bang chung Windows that la tools/b7_5_launcher_selftest.py). Ket qua Windows that: NOT TESTED cho den khi co."""
import importlib.util
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAT = os.path.join(ROOT, "run_lnm.bat")
spec = importlib.util.spec_from_file_location("b7_5_launcher_selftest", os.path.join(ROOT, "tools", "b7_5_launcher_selftest.py"))
ST = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ST)


def _bat():
    return open(BAT, "rb").read().decode("ascii")


# ============================================================ mo phong tap con cmd
class _Done(Exception):
    pass


def _parse(lines):
    """Cay: ('line', text) | ('block', header, children). Mo khoi: dong ket thuc '('; dong khoi: ')'."""
    root, stack = [], []
    cur = root
    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        if s == ")":
            cur = stack.pop()
            continue
        if s.endswith("(") and not s.lower().startswith("rem"):
            node = ("block", s[:-1].strip(), [])
            cur.append(node)
            stack.append(cur)
            cur = node[2]
            continue
        cur.append(("line", s))
    assert not stack, "ngoac khong can bang"
    return root


class Cmd:
    def __init__(self, text, installed, python, noninteractive=True):
        self.nodes = _parse([l for l in text.replace("\r", "").split("\n")])
        self.installed, self.python = installed, python        # installed: list|None (None = khong co py); python: "3.x"|None
        self.env = {"LNM_NONINTERACTIVE": "1"} if noninteractive else {}
        self.el, self.out, self.calls, self.exit, self.started = 0, [], [], None, False
        self.labels = {n[1][1:].strip(): i for i, n in enumerate(self.nodes) if n[0] == "line" and n[1].startswith(":")}

    def sub(self, s, loopvar=None):
        if loopvar:
            s = s.replace("%%V", loopvar)
        return re.sub(r"%([A-Za-z_]+)%", lambda m: self.env.get(m.group(1), ""), s)

    def run(self):
        pc = 0
        try:
            while pc < len(self.nodes):
                n = self.nodes[pc]
                pc += 1
                if n[0] == "line" and n[1].startswith(":"):
                    if n[1][1:].strip() == "start":
                        self.started = True
                        raise _Done
                    continue
                tgt = self.exec_node(n, None)
                if tgt:
                    pc = self.labels[tgt]
        except _Done:
            pass
        return self

    def exec_node(self, n, lv):
        if n[0] == "block":
            h = n[1]
            m = re.match(r"for %%V in \(([^)]*)\) do$", h)
            if m:
                for v in m.group(1).split():
                    for c in n[2]:
                        t = self.exec_node(c, v)
                        assert not t, "goto trong khoi khong duoc mo phong"
                return None
            m = re.match(r"if (not )?defined (\w+)$", h)
            if m:
                cond = (m.group(2) in self.env) != bool(m.group(1))
                if cond:
                    for c in n[2]:
                        t = self.exec_node(c, lv)
                        assert not t
                return None
            if h.startswith("if not \"%RC%\"") or h.startswith("if not \"%rc%\""):
                return None
            raise AssertionError("khoi chua ho tro: " + h)
        return self.handle(self.sub(n[1], lv))

    def handle(self, s):
        low = s.lower()
        if low.startswith(("rem", "@echo", "setlocal", "chcp", "cd /d", "pause")):
            if low.startswith("pause"):
                self.out.append("PAUSE")
            return None
        m = re.match(r'set "?([A-Za-z_]+)=(.*?)"?$', s)
        if m and low.startswith("set "):
            if m.group(2) == "":                                # 'set "X="' xoa bien (nhu cmd that)
                self.env.pop(m.group(1), None)
            else:
                self.env[m.group(1)] = m.group(2)
            return None
        m = re.match(r"where (py|python)\b", low)
        if m:
            have = self.installed is not None if m.group(1) == "py" else self.python is not None
            self.el = 0 if have else 1
            return None
        m = re.match(r"if (not )?errorlevel (\d+) (.+)$", s)
        if m:
            cond = (self.el >= int(m.group(2))) != bool(m.group(1))
            return self.handle(m.group(3)) if cond else None
        m = re.match(r"if (not )?defined (\w+) (.+)$", s)
        if m:
            cond = (m.group(2) in self.env) != bool(m.group(1))
            return self.handle(m.group(3)) if cond else None
        m = re.match(r"goto (\w+)$", s)
        if m:
            return m.group(1)
        m = re.match(r"exit /b (\d+)$", low)
        if m:
            self.exit = int(m.group(1))
            raise _Done
        if low.startswith("echo"):
            self.out.append(s[4:].strip())
            return None
        m = re.match(r"call (py|python) (.*)$", s)
        if m:
            self.probe(m.group(1), m.group(2))
            return None
        raise AssertionError("lenh chua ho tro: " + s)

    def probe(self, exe, args):
        self.calls.append("%s %s" % (exe, args))
        if exe == "py":
            first = args.split()[0]
            if first == "-3":                                   # ban chon 'ban 3 moi nhat'
                self.el = 0 if self.installed else 103
                return
            ver = first[1:]
            self.el = 0 if ver in (self.installed or []) else 103
            return
        assert exe == "python"
        minor = int(self.python.split(".")[1])
        if "in ((" in args:                                     # phep thu ma tran: doc dung bo (3,x) tu CHINH tep .bat
            allowed = {int(x) for x in re.findall(r"\(3,(\d+)\)", args)}
            self.el = 0 if minor in allowed else 1
        else:
            self.el = 0 if minor >= 9 else 1


def run_scenario(text, installed, python):
    return Cmd(text, installed, python).run()


def _expect_check(c, expect):
    if expect[0] == "run":
        want = "python" if expect[1].startswith("FAKE_PYTHON_RUN") else "py -" + expect[1].split("version=")[1]
        assert c.started and c.env.get("PYEXE") == want and c.exit is None, (c.env.get("PYEXE"), c.out, c.exit)
    else:
        assert not c.started and c.exit == 3 and any("Khong tim thay Python" in o for o in c.out) and "PYEXE" not in c.env, (c.out, c.exit)


@pytest.mark.parametrize("name,py,python,expect", ST.SCENARIOS, ids=[s[0].split()[0] for s in ST.SCENARIOS])
def test_mo_phong_chay_chinh_tep_bat_theo_11_kich_ban(name, py, python, expect):
    c = run_scenario(_bat(), py, python)
    _expect_check(c, expect)
    assert not any(x.startswith("py -3 ") or x == "py -3" for x in c.calls), c.calls     # khong bao gio goi 'py -3' tran
    assert "PAUSE" not in c.out


def test_may_pilot_chi_co_3_14_va_3_15_chon_3_14_khong_chon_3_15():
    c = run_scenario(_bat(), ["3.14", "3.15"], None)
    assert c.started and c.env["PYEXE"] == "py -3.14" and all(x.startswith("py -3.") for x in c.calls)
    assert [x.split()[1] for x in c.calls] == ["-3.13", "-3.12", "-3.11", "-3.9", "-3.14", "-3.14"]       # thu theo thu tu; lan cuoi la kiem tra >=3.9


def test_thu_tu_uu_tien_khi_co_nhieu_ban_va_dung_ngay_khi_gap_ban_dau_tien():
    c = run_scenario(_bat(), ["3.9", "3.11", "3.12", "3.13", "3.14", "3.15"], "3.12")
    probes = [x for x in c.calls if x.endswith("<nul")]                                  # lan thu (probe); khong tinh lan kiem tra >=3.9 sau khi chon
    assert c.env["PYEXE"] == "py -3.13" and len(probes) == 1 and probes[0].split()[1] == "-3.13"


def test_khong_co_python_launcher_va_khong_co_python_la_ma_3_co_thong_bao():
    c = run_scenario(_bat(), None, None)
    assert c.exit == 3 and any("Khong tim thay Python" in o for o in c.out) and c.calls == []


# ---- kiem tra mo phong CO bat duoc loi: bien the co y lam sai phai bi phat hien
def _mut(old, new):
    t = _bat()
    assert old in t
    return t.replace(old, new)


def test_bien_the_them_3_15_vao_danh_sach_bi_phat_hien():
    c = run_scenario(_mut("(3.13 3.12 3.11 3.9 3.14)", "(3.15 3.13 3.12 3.11 3.9 3.14)"), ["3.15"], None)
    assert c.started and c.env["PYEXE"] == "py -3.15"                                   # kich ban S11 se FAIL voi bien the nay
    with pytest.raises(AssertionError):
        _expect_check(c, ("none",))


def test_bien_the_dao_thu_tu_bi_phat_hien():
    c = run_scenario(_mut("(3.13 3.12 3.11 3.9 3.14)", "(3.9 3.11 3.12 3.13 3.14)"), ["3.13", "3.12"], None)
    assert c.env["PYEXE"] == "py -3.12" or c.env["PYEXE"] == "py -3.13"
    with pytest.raises(AssertionError):
        _expect_check(run_scenario(_mut("(3.13 3.12 3.11 3.9 3.14)", "(3.9 3.11 3.12 3.13 3.14)"), ["3.13", "3.9"], None), ("run", "FAKE_PY_RUN version=3.13"))


def test_bien_the_nhan_python_3_15_qua_fallback_bi_phat_hien():
    c = run_scenario(_mut("(3,14))", "(3,14),(3,15))"), None, "3.15")
    assert c.started
    with pytest.raises(AssertionError):
        _expect_check(c, ("none",))


# ============================================================ kiem tra tinh
def _code_lines():
    return [l for l in _bat().split("\r\n") if l.strip() and not l.strip().lower().startswith("rem")]


def test_dinh_dang_CRLF_ASCII_va_giu_cac_bien_moi_truong_va_ma_thoat_cu():
    raw = open(BAT, "rb").read()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"") and all(b < 128 for b in raw)
    t = raw.decode("ascii")
    for must in ("LNM_NO_BROWSER", "LNM_NONINTERACTIVE", "--data-dir", "LNM_DATA_DIR", "exit /b 3", "exit /b %RC%", "Khong tim thay Python", "-m lnm_ui"):
        assert must in t, must
    assert "version_info >= (3,9)" in t


def test_khong_dung_py_3_tran_o_dong_lenh_nao():
    for l in _code_lines():
        assert not re.search(r"\bpy\s+-3(\s|$|\")", l), l                                 # 'py -3' tran bi cam; 'py -3.13' / 'py -%%V' duoc phep
    t = _bat()
    assert re.search(r"for %%V in \(3\.13 3\.12 3\.11 3\.9 3\.14\) do \(", t)                   # dung 5 phien ban, dung thu tu


def test_ma_tran_fallback_python_va_khong_co_3_15_trong_lenh():
    t = "\r\n".join(l for l in _code_lines() if not l.strip().lower().startswith("echo"))      # thong bao co nhac 3.14/3.15 (de noi chua kiem chung) -> khong tinh
    assert "((3,9),(3,11),(3,12),(3,13),(3,14))" in t
    assert not re.search(r"3[.,]\s?1(0|5|6)", t), t


def test_tat_tu_cai_dat_cua_python_install_manager_truoc_khi_goi_py():
    t = _bat()
    a = t.index('set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0"')
    assert a < t.index("call py -%%V") and a < t.index("where py")
    assert "<nul" in t


def test_khong_cai_dat_khong_tai_goi_khong_nang_quyen_khong_powershell():
    t = "\n".join(_code_lines()).lower()
    for bad in ("pip ", "winget", "curl", "invoke-webrequest", "msiexec", "runas", "powershell", "bitsadmin", "certutil", "setx", "reg add", "python-3", "get-pip", "choco", "scoop"):
        assert bad not in t, bad


@pytest.mark.skipif(not os.path.isfile(BAT + ".bak_b7_5"), reason="khong co ban sao luu .bak (vd. dang chay tu goi giai nen)")
def test_phan_chon_python_nam_truoc_nhan_start_va_khong_doi_phan_khoi_chay():
    t = _bat()
    assert t.index(":nopy") < t.index(":start") < t.index("-m lnm_ui")
    old = open(BAT + ".bak_b7_5", "rb").read().decode("ascii")
    tail_new = t[t.index(':start\r\n') + 7:]
    tail_old = old[old.index('if not defined LNM_DATA_DIR'):]
    # phan khoi chay: chi them hien thi Python; cac lenh co so (data-dir, bien moi truong, ma thoat) khong doi
    for line in ('if not defined LNM_DATA_DIR set "LNM_DATA_DIR=%LOCALAPPDATA%\\LNM\\data"', "set PYTHONDONTWRITEBYTECODE=1", "set PYTHONIOENCODING=utf-8",
                 '%PYEXE% -m lnm_ui --data-dir "%LNM_DATA_DIR%" %OPENARG% %*', 'set "RC=%ERRORLEVEL%"', "exit /b %RC%"):
        assert line in tail_new and line in tail_old, line


# ============================================================ cong cu tu kiem tra tren Windows (logic chay duoc tren Linux)
def test_selftest_bang_kich_ban_khop_voi_mo_phong_va_co_ca_may_pilot():
    names = [s[0] for s in ST.SCENARIOS]
    assert len(names) == 11 and any("3.14 va 3.15" in n and "chon 3.14" in n for n in names) and any("chi 3.15" in n and "ma 3" in n for n in names)
    assert any(s[1] is None and s[2] is None for s in ST.SCENARIOS) and any(s[1] and len(s[1]) >= 3 for s in ST.SCENARIOS)


def test_selftest_evaluate_phat_hien_py_3_tran_cai_dat_va_ma_thoat_sai():
    ok = ST.evaluate(("run", "FAKE_PY_RUN version=3.13"), 0, "FAKE_PY_RUN version=3.13\n", "py -3.13 -c import sys\n")
    assert ok[0] == "PASS"
    assert ST.evaluate(("run", "FAKE_PY_RUN version=3.13"), 0, "FAKE_PY_RUN version=3.13", "py -3 -c x\n")[0] == "FAIL"
    assert ST.evaluate(("run", "X"), 0, "FAKE_PY_RUN version=3.13", "BARE_PY_3_USED\n")[0] == "FAIL"
    assert ST.evaluate(("none",), 3, "Khong tim thay Python phu hop", "py -3.13 -c import sys\n")[0] == "PASS"
    assert ST.evaluate(("none",), 0, "Khong tim thay Python", "")[0] == "FAIL"
    assert ST.evaluate(("none",), 3, "ok", "")[0] == "FAIL"
    assert ST.evaluate(("none",), 3, "Khong tim thay Python FAKE_PY_RUN version=3.15", "")[0] == "FAIL"
    assert ST.evaluate(("none",), 3, "Khong tim thay Python", "py install 3.13\n")[0] == "FAIL"


def test_selftest_stub_khong_chua_lenh_cai_dat_va_ghi_nhat_ky_goi():
    for stub in (ST.PY_STUB, ST.PYTHON_STUB):
        assert "LNM_STUB_LOG" in stub and "install" not in stub.lower() and "curl" not in stub.lower()
    assert "BARE_PY_3_USED" in ST.PY_STUB


@pytest.mark.skipif(os.name == "nt", reason="tren Windows script chay that")
def test_selftest_tren_he_khong_phai_Windows_tu_choi_va_ghi_NOT_TESTED(capsys):
    assert ST.main([]) == 2
    assert "NOT TESTED" in capsys.readouterr().out
