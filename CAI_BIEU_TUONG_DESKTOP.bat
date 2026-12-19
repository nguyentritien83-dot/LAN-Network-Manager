@echo off
rem ============================================================================
rem  LNM - Tao bieu tuong "LAN Network Manager (LNM)" ngoai man hinh (Desktop) + Start Menu.
rem  Bam dup shortcut se chay app\run_lnm.bat (cua so den thu nho xuong thanh tac vu; trinh duyet tu mo).
rem  Khong can Administrator. Khong sua registry. Khong sua Python, khong sua du lieu.
rem  Phai GIAI NEN file zip truoc, dat thu muc o cho CO DINH (vd C:\LNM), roi chay file nay.
rem  Hoan tac: GO_BIEU_TUONG_DESKTOP.bat (chi xoa 2 shortcut; khong dong toi ung dung/du lieu).
rem ============================================================================
setlocal
chcp 65001 >nul
set "HERE=%~dp0"
set "RUN=%HERE%app\run_lnm.bat"
set "ICO=%HERE%LNM.ico"
if not exist "%RUN%" goto nofile
echo %HERE%| findstr /i /c:"\AppData\Local\Temp" /c:"\Windows\Temp" >nul
if not errorlevel 1 goto intemp
if not exist "%ICO%" set "ICO="
set "LNM_RUN=%RUN%"
set "LNM_ICO=%ICO%"
set "LNM_WD=%HERE%app"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $dirs=@([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs')); foreach($d in $dirs){ if(-not $d){continue}; $p=Join-Path $d 'LAN Network Manager (LNM).lnk'; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($p); $s.TargetPath=$env:LNM_RUN; $s.WorkingDirectory=$env:LNM_WD; if($env:LNM_ICO){$s.IconLocation=$env:LNM_ICO+',0'}; $s.WindowStyle=7; $s.Description='LAN Network Manager'; $s.Save(); Write-Host ('Da tao: '+$p) }"
if errorlevel 1 goto fail
echo.
echo XONG. Bam dup bieu tuong "LAN Network Manager (LNM)" tren Desktop de chay.
echo - Cua so den thu nho o thanh tac vu la may chu; KHONG dong no khi dang dung.
echo - Muon tat: vao Cai dat trong giao dien, bam "Thoat ung dung".
echo - Dung di chuyen/xoa thu muc nay, neu di chuyen thi chay lai file nay de tao lai bieu tuong.
if not defined LNM_NONINTERACTIVE pause
exit /b 0
:nofile
echo KHONG tim thay: %RUN%
echo Hay giai nen DAY DU file zip roi chay lai file nay tu thu muc vua giai nen.
goto fail
:intemp
echo Dang chay trong thu muc tam. Hay GIAI NEN file zip ra mot thu muc co dinh ^(vi du C:\LNM^) roi chay lai.
goto fail
:fail
echo.
echo THAT BAI. Khong co tep nao bi xoa hay ghi de.
if not defined LNM_NONINTERACTIVE pause
exit /b 1
