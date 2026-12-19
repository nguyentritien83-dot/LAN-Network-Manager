@echo off
rem Dung MOT file LNM_B8_Setup.exe (onefile: bo cai dat + ung dung). Khong Administrator. Can py -3.13 x64 + Internet (pip tai PyInstaller 6.22.3 vao venv rieng).
rem Ket qua: exe_build\out_single_<thoigian>\LNM_B8_Setup.exe + LNM_B8_Setup.exe.sha256.txt ; khong ghi de ket qua cu.
setlocal
chcp 65001 >nul
cd /d "%~dp0.."
call py -3.13 -c "import sys,struct;sys.exit(0 if struct.calcsize('P')==8 else 1)" >nul 2>&1
if errorlevel 1 ( echo KHONG tim thay Python 3.13 64-bit qua "py -3.13". Dung lai. & goto fail )
for /f %%i in ('py -3.13 -c "import time;print(time.strftime('%%Y%%m%%d_%%H%%M%%S'))"') do set "TS=%%i"
set "OUT=%CD%\exe_build\out_single_%TS%"
set "VENV=%CD%\exe_build\build_venv"
if not exist "%VENV%\Scripts\python.exe" ( call py -3.13 -m venv "%VENV%" || goto fail )
"%VENV%\Scripts\python.exe" -m pip install pyinstaller==6.22.3 || goto fail
"%VENV%\Scripts\python.exe" -m pip freeze > "%CD%\exe_build\pip_freeze_%TS%.txt"
"%VENV%\Scripts\python.exe" -m PyInstaller exe_build\lnm_b8_single.spec --noconfirm --distpath "%OUT%" --workpath "%OUT%\work" || goto fail
"%VENV%\Scripts\python.exe" -c "import hashlib,sys;p=sys.argv[1];h=hashlib.sha256(open(p,'rb').read()).hexdigest();open(p+'.sha256.txt','x').write(h+'  LNM_B8_Setup.exe\n');print('SHA256:',h)" "%OUT%\LNM_B8_Setup.exe" || goto fail
echo.
echo XONG. File duy nhat: %OUT%\LNM_B8_Setup.exe
echo Bam dup file nay tren may can cai -> chon 1 (Cai dat). CHUA kiem thu tren Windows cho den khi anh chay theo EXE_SINGLE_GUIDE_VI.md.
pause
exit /b 0
:fail
echo.
echo THAT BAI. Dan dong loi cho ky su. Khong co tep nao bi xoa hay ghi de.
pause
exit /b 1
