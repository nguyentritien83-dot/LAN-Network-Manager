@echo off
rem Dung LNM_B8.exe (PyInstaller, thu muc) tren Windows. Khong Administrator, khong cai Python, khong sua PATH.
rem Can: py -3.13 (x64) co san + Internet de pip tai PyInstaller 6.22.3 (chi luc dung, trong venv rieng exe_build\build_venv).
rem Ket qua: exe_build\out_<thoigian>\ ; khong ghi de ket qua cu.
setlocal
chcp 65001 >nul
cd /d "%~dp0.."
call py -3.13 -c "import sys,struct;sys.exit(0 if struct.calcsize('P')==8 else 1)" >nul 2>&1
if errorlevel 1 ( echo KHONG tim thay Python 3.13 64-bit qua "py -3.13". Dung lai. & goto fail )
for /f %%i in ('py -3.13 -c "import time;print(time.strftime('%%Y%%m%%d_%%H%%M%%S'))"') do set "TS=%%i"
set "OUT=%CD%\exe_build\out_%TS%"
set "VENV=%CD%\exe_build\build_venv"
if not exist "%VENV%\Scripts\python.exe" ( call py -3.13 -m venv "%VENV%" || goto fail )
"%VENV%\Scripts\python.exe" -m pip install pyinstaller==6.22.3 || goto fail
"%VENV%\Scripts\python.exe" -m pip freeze > "%CD%\exe_build\pip_freeze_%TS%.txt"
"%VENV%\Scripts\python.exe" -m PyInstaller exe_build\lnm_b8.spec --noconfirm --distpath "%OUT%\dist" --workpath "%OUT%\work" || goto fail
"%VENV%\Scripts\python.exe" exe_build\make_hashes.py "%OUT%\dist\LNM_B8" "%OUT%\LNM_B8_EXE_HASHES.txt" --zip "%OUT%\LNM_B8_EXE_WIN_x64.zip" || goto fail
echo.
echo XONG. Thu muc: %OUT%\dist\LNM_B8\LNM_B8.exe
echo ZIP: %OUT%\LNM_B8_EXE_WIN_x64.zip (SHA256 o cuoi %OUT%\LNM_B8_EXE_HASHES.txt)
echo CHUA kiem thu tren Windows cho den khi chay theo EXE_B8_GUIDE_VI.md muc 3.
pause
exit /b 0
:fail
echo.
echo THAT BAI. Dan dong loi cho ky su. Khong co tep nao bi xoa hay ghi de.
pause
exit /b 1
