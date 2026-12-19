@echo off
rem Go bieu tuong LNM: chi xoa 2 shortcut "LAN Network Manager (LNM).lnk" (Desktop + Start Menu). Khong dong toi ung dung va du lieu.
setlocal
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "foreach($d in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){ if(-not $d){continue}; $p=Join-Path $d 'LAN Network Manager (LNM).lnk'; if(Test-Path $p){Remove-Item $p -Force; Write-Host ('Da xoa: '+$p)} else {Write-Host ('Khong co: '+$p)} }"
if not defined LNM_NONINTERACTIVE pause
exit /b 0
