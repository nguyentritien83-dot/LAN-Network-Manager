# LNM B5 - GOI KIEM THU WINDOWS. Chay TRONG MAY AO (hoac may thu) Windows 10/11 x64. KHONG chay tren may that/may benh vien.
# TRANG THAI: script nay CHUA TUNG DUOC THUC THI tren Windows (chi ra soat tinh).
#
# LNM khong dung mang. Script KHONG quet mang, KHONG ket noi thiet bi/switch/router, KHONG dung credential. Ket noi mang duy nhat co the xay ra:
#   "pip install pytest" (PyPI). Muon tat han: dung -OfflineWheelDir <thu muc chua pytest va phu thuoc da tai san>.
# Script chi ghi vao: thu muc ket qua (-ResultsDir, mac dinh <du an>\results), moi truong ao <du an>\.venv_pyX.Y, va thu muc tam cua pytest.
# KHONG sua ACL he thong. Phan ACL (-WithAcl) chi tao/xoa quyen tren thu muc tam cua pytest, va CHI chay khi may duoc nhan dien la may ao.
#
# Vi du:   Set-ExecutionPolicy -Scope Process Bypass
#          .\tools\run_windows_vm_tests.ps1 -PyLauncherVersion 3.9 -WithAcl
# Ma thoat: 0 = tat ca pass; 1 = co test that bai; 2 = tu choi chay (ACL tren may khong phai may ao); 3 = loi moi truong (khong co Python/venv/pip/pytest/probe).
param(
    [string]$PyLauncherVersion = "3.9",
    [switch]$WithAcl,
    [string]$ResultsDir = "",
    [string]$OfflineWheelDir = ""
)
$ErrorActionPreference = "Continue"      # lenh goc ghi stderr khong duoc lam script dung (Windows PowerShell 5.1); tu kiem tra $LASTEXITCODE
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if ($PyLauncherVersion -notmatch '^\d+\.\d+$') { Write-Host "PyLauncherVersion khong hop le (vi du 3.9)"; exit 3 }
if ($ResultsDir -eq "") { $ResultsDir = Join-Path $root "results" }
New-Item -ItemType Directory -Force $ResultsDir | Out-Null
$tag = "py$PyLauncherVersion"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONDONTWRITEBYTECODE = "1"

# --- 1. Bao ve phan ACL: chi trong may ao
if ($WithAcl) {
    $cs = Get-CimInstance Win32_ComputerSystem
    $isVm = (("{0} {1}" -f $cs.Manufacturer, $cs.Model) -match "Virtual|VMware|KVM|HVM|QEMU|Xen|innotek")
    if (-not $isVm) {
        Write-Host ("TU CHOI: -WithAcl chi duoc chay trong may ao. May nay: {0} / {1}" -f $cs.Manufacturer, $cs.Model)
        exit 2
    }
}

# --- 2. Python
py -$PyLauncherVersion -c "import sys,platform;print(sys.version);print(platform.architecture());print(platform.platform())" 2>&1 | Out-File -Encoding utf8 (Join-Path $ResultsDir "env_$tag.txt")
if ($LASTEXITCODE -ne 0) { Write-Host "Khong co Python $PyLauncherVersion (lenh 'py -$PyLauncherVersion' that bai)"; exit 3 }
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,OSArchitecture | Format-List | Out-File -Encoding utf8 (Join-Path $ResultsDir "os_$tag.txt")
Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model,TotalPhysicalMemory | Format-List | Out-File -Encoding utf8 (Join-Path $ResultsDir "machine_$tag.txt")

# --- 3. Hash ma nguon (truoc khi chay)
Get-ChildItem -Recurse -File lnm,tests,tools,fixtures -Include *.py,*.json,*.ps1 |
    Get-FileHash -Algorithm SHA256 | Select-Object Hash,Path | Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path $ResultsDir "hash_$tag.csv")

# --- 4. Moi truong ao + pytest
$venv = Join-Path $root (".venv_" + $tag)
py -$PyLauncherVersion -m venv $venv
if ($LASTEXITCODE -ne 0) { Write-Host "Tao venv that bai"; exit 3 }
$py = Join-Path $venv "Scripts\python.exe"
if ($OfflineWheelDir -ne "") { & $py -m pip install --quiet --no-index --find-links $OfflineWheelDir pytest 2>&1 | Out-File -Encoding utf8 (Join-Path $ResultsDir "pip_$tag.txt") }
else { & $py -m pip install --quiet pytest 2>&1 | Out-File -Encoding utf8 (Join-Path $ResultsDir "pip_$tag.txt") }
& $py -c "import pytest" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host "Khong co pytest (xem pip_$tag.txt)"; exit 3 }

# --- 5. Probe nen tang (dau ra chi ASCII)
& $py tools\platform_probe.py 2>&1 | Out-File -Encoding ascii (Join-Path $ResultsDir "probe_$tag.json")
$probeCode = $LASTEXITCODE

# --- 6. Toan bo pytest (co test Windows that). Bien ACL chi dat khi da qua buoc 1 va xoa sau khi chay.
if ($WithAcl) { $env:LNM_VM_ACL_TESTS = "1" } else { Remove-Item Env:\LNM_VM_ACL_TESTS -ErrorAction SilentlyContinue }
$out = Join-Path $ResultsDir "pytest_$tag.txt"
& $py -m pytest -q -p no:cacheprovider -rsA tests 2>&1 | Out-File -Encoding utf8 $out
$testCode = $LASTEXITCODE
Remove-Item Env:\LNM_VM_ACL_TESTS -ErrorAction SilentlyContinue
Get-Content $out -Tail 25

# --- 7. Tom tat
$summary = [ordered]@{ python = $PyLauncherVersion; with_acl = [bool]$WithAcl; probe_exit = $probeCode; pytest_exit = $testCode; results_dir = $ResultsDir }
($summary | ConvertTo-Json) | Out-File -Encoding ascii (Join-Path $ResultsDir "summary_$tag.json")
Write-Host "Ket qua da ghi vao: $ResultsDir  (xem lai, khong chua mat khau/credential; co the chua ten may/ten nguoi dung trong duong dan)"
if ($testCode -ne 0 -or $probeCode -ne 0) { exit 1 }
exit 0
