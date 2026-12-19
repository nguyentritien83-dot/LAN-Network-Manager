@echo off
rem Tao shortcut "LAN Network Manager" ngoai man hinh (Desktop) tro toi LNM_B8.exe. Khong Administrator, khong doi cau hinh Windows.
rem Dung: CREATE_DESKTOP_SHORTCUT.bat                      -> tu tim ban dung moi nhat o exe_build\out_*\dist\LNM_B8\LNM_B8.exe
rem       CREATE_DESKTOP_SHORTCUT.bat "D:\LNM\app\LNM_B8\LNM_B8.exe" ["D:\LNM\data"]   -> chi ro duong dan exe (va thu muc du lieu, tuy chon)
rem Khong ghi de shortcut cu: neu da co thi tao them ban co gio. Hoan tac: xoa shortcut tren Desktop (khong anh huong ung dung/du lieu).
setlocal
chcp 65001 >nul
set "EXE=%~1"
set "LNM_ARGS="
if not "%~2"=="" set "LNM_ARGS=--data-dir "%~2""
if not defined EXE (
  for /f "delims=" %%D in ('dir /b /ad /o-n "%~dp0out_*" 2^>nul') do if not defined EXE if exist "%~dp0%%D\dist\LNM_B8\LNM_B8.exe" set "EXE=%~dp0%%D\dist\LNM_B8\LNM_B8.exe"
)
if not defined EXE ( echo KHONG tim thay LNM_B8.exe. Chay BUILD_LNM_B8_EXE.bat truoc, hoac truyen duong dan exe lam tham so. & goto fail )
if not exist "%EXE%" ( echo KHONG ton tai: %EXE% & goto fail )
set "LNM_EXE=%EXE%"
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $exe=$env:LNM_EXE; $d=[Environment]::GetFolderPath('Desktop'); $p=Join-Path $d 'LAN Network Manager.lnk'; if(Test-Path $p){$p=Join-Path $d ('LAN Network Manager '+(Get-Date -Format yyyyMMdd_HHmmss)+'.lnk')}; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($p); $s.TargetPath=$exe; $s.Arguments=$env:LNM_ARGS; $s.WorkingDirectory=(Split-Path $exe); $s.IconLocation=$exe+',0'; $s.WindowStyle=7; $s.Description='LAN Network Manager'; $s.Save(); Write-Host ('Da tao shortcut: '+$p)"
if errorlevel 1 goto fail
echo Tro toi: %EXE%
echo Bam dup shortcut de mo LNM (cua so nho xuong thanh tac vu la may chu; dong ung dung bang "Thoat ung dung" trong giao dien).
if not defined LNM_NONINTERACTIVE pause
exit /b 0
:fail
echo THAT BAI. Dan dong loi cho ky su. Khong co tep nao bi xoa hay ghi de.
if not defined LNM_NONINTERACTIVE pause
exit /b 1
