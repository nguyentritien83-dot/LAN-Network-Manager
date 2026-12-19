# PyInstaller spec - LNM B8.3 (onedir, console). Chay: python -m PyInstaller exe_build\lnm_b8.spec
import os
from PyInstaller.utils.hooks import collect_submodules
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
hidden = collect_submodules("lnm") + collect_submodules("lnm_ui") + collect_submodules("lnm_notify") + ["lnm_notify_tool"]
datas = [(os.path.join(ROOT, "lnm_ui", "static"), "lnm_ui/static"), (os.path.join(ROOT, "fixtures"), "fixtures")]
a = Analysis([os.path.join(ROOT, "tools", "lnm_exe_entry.py")], pathex=[ROOT, os.path.join(ROOT, "tools")], datas=datas, hiddenimports=hidden, excludes=["tkinter", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="LNM_B8", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="LNM_B8", upx=False)
