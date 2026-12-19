@echo off
REM Dong goi LNM thanh .exe MOT TEP bang PyInstaller. CHAY TREN MAY WINDOWS CO PYTHON 3.9+ (64-bit).
REM CHUA duoc kiem thu tren Windows. Can cai PyInstaller truoc (viec cai dat do ban tu quyet dinh):
REM     py -3 -m pip install pyinstaller
cd /d "%~dp0\.."
py -3 -m PyInstaller --noconfirm --clean --onefile --name LNM_B8 ^
  --add-data "lnm_ui\static;lnm_ui\static" --add-data "fixtures;fixtures" ^
  --paths "." --collect-submodules lnm --collect-submodules lnm_ui ^
  tools\lnm_exe_entry.py
if errorlevel 1 (echo LOI: dong goi that bai & exit /b 1)
echo Xong: dist\LNM_B8.exe
echo Kiem tra hash:  certutil -hashfile dist\LNM_B8.exe SHA256
echo Chay: bam dup LNM_B8.exe (cua so den la may chu; dong cua so = tat LNM). Du lieu: %%LOCALAPPDATA%%\LNM\data
