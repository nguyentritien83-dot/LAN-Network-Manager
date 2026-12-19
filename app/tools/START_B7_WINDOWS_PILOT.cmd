@echo off
rem Nhap dup file nay de chay kiem thu pilot (goi START_B7_WINDOWS_PILOT.ps1 cung thu muc). Khong can Administrator.
rem ExecutionPolicy Bypass chi ap dung cho tien trinh nay, khong doi cau hinh Windows.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0START_B7_WINDOWS_PILOT.ps1" %*
echo.
echo Ma thoat: %ERRORLEVEL%
pause
