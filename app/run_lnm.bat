@echo off
rem ============================================================================
rem  LAN Network Manager (LNM) B6 - khoi chay giao dien Demo/Fixture tren Windows
rem  Khong can quyen Administrator. Khong quet mang, khong ket noi thiet bi.
rem  Dong ung dung: bam "Thoat ung dung" trong Cai dat, hoac Ctrl+C trong cua so nay.
rem  Bien moi truong tuy chon: LNM_NO_BROWSER=1 (khong mo trinh duyet), LNM_NONINTERACTIVE=1 (khong 'pause'; dung cho kiem thu tu dong).
rem  Tham so: run_lnm.bat [--data-dir D:\LNM\data] [--port 8765]   (mac dinh data: %LOCALAPPDATA%\LNM\data)
rem
rem  B7.7: thu py -3.13, 3.12, 3.11, 3.9, roi 3.14 (xep cuoi de khong doi lua chon cu). KHONG ho tro 3.15, khong dung "py -3".
rem  Khong tu cai Python, khong tai goi. Khong tim thay -> huong dan + ma thoat 3.
rem  Ma thoat: 0 ok, 2 tham so sai, 3 loi du lieu/khong co Python phu hop, 4 cong ban.
rem  TRANG THAI (B7.7): da kiem tren Windows 11 + Python 3.14.10 ngay 2026-12-16 (khoi chay that + 11 kich ban).
rem ============================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0"
rem Python Install Manager moi co the tu cai Python khi goi "py -X.Y": tat han trong tien trinh nay.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0"
set "PYEXE="
where py >nul 2>&1
if errorlevel 1 goto trypython
for %%V in (3.13 3.12 3.11 3.9 3.14) do (
  if not defined PYEXE (
    call py -%%V -c "import sys" >nul 2>&1 <nul
    if not errorlevel 1 set "PYEXE=py -%%V"
  )
)
:trypython
if defined PYEXE goto havepy
where python >nul 2>&1
if errorlevel 1 goto nopy
call python -c "import sys; sys.exit(0 if sys.version_info[:2] in ((3,9),(3,11),(3,12),(3,13),(3,14)) else 1)" >nul 2>&1 <nul
if errorlevel 1 goto nopy
set "PYEXE=python"
:havepy
call %PYEXE% -c "import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)"
if errorlevel 1 goto nopy
goto start
:nopy
echo Khong tim thay Python phu hop. LNM chi chay tren Python 3.13 (uu tien), 3.12, 3.11, 3.9 hoac 3.14 (64-bit) da kiem chung.
echo Cai Python 3.13 tu python.org roi chay lai. Ban 3.15 CHUA duoc kiem chung nen khong duoc tu chon.
echo Script nay khong tu cai Python va khong tai goi nao.
if not defined LNM_NONINTERACTIVE pause
exit /b 3
:start
if not defined LNM_DATA_DIR set "LNM_DATA_DIR=%LOCALAPPDATA%\LNM\data"
set PYTHONDONTWRITEBYTECODE=1
set PYTHONIOENCODING=utf-8
echo Dang khoi dong LAN Network Manager ^(Demo/Fixture^)... Python: %PYEXE%. Du lieu: %LNM_DATA_DIR%
set "OPENARG=--open"
if defined LNM_NO_BROWSER set "OPENARG="
%PYEXE% -m lnm_ui --data-dir "%LNM_DATA_DIR%" %OPENARG% %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" ( echo Ung dung ket thuc voi ma %RC%. ^(3=loi du lieu/Python, 4=cong ban, 2=tham so^) & if not defined LNM_NONINTERACTIVE pause )
exit /b %RC%
