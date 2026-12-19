# LNM B7 - TU DONG HOA WINDOWS PILOT (mot lenh). Windows PowerShell 5.1. KHONG can Administrator.
# TRANG THAI: script nay CHUA TUNG DUOC THUC THI tren Windows (khong co PowerShell/Windows trong moi truong phat trien). Ket qua = NOT TESTED cho den khi co ket qua that.
#
# Cach chay (khong can giai nen truoc, khong can nam trong thu muc nao):
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\START_B7_WINDOWS_PILOT.ps1
# (ExecutionPolicy Bypass chi ap dung cho tien trinh nay; khong doi cau hinh Windows.)
#
# Script lam gi: tim LNM_B7_portable.zip (thu muc script, thu muc hien tai, Downloads, Desktop, Documents), chi nhan ban co dung SHA256,
# sao chep sang thu muc kiem thu MOI trong %USERPROFILE%\LNM_B7_Pilot\run_<thoi gian> (khong ghi de), giai nen, tu tim run_lnm.bat de xac dinh thu muc goc,
# kiem tra file can thiet, goi tools\run_b7_windows_tests.ps1, gom ket qua va nhat ky vao results_b7.
# Khong lam: khong sua PATH/cau hinh Windows, khong cai/go Python, khong quet mang (chi 127.0.0.1 + IP cua chinh may trong test W06), khong xoa du lieu,
# khong sua file ZIP goc, khong can Administrator. Chi che do Demo/Fixture.
# Ma thoat: 0 = tat ca muc tu dong PASS; 1 = co FAIL; 3 = khong chay duoc (thieu goi/hash sai/thieu Python/dang chay Administrator ...).
param(
    [string]$ZipPath = "",
    [string]$PyLauncherVersion = "",
    [int]$Port = 18765,
    [switch]$AllowElevated
)
$ExpectedSha256 = "6db83843c88a45f2bdfc654fa7e662c83c137e4d4be6abfcb2b09173a54df7bb"
$ErrorActionPreference = "Continue"
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$userRoot = Join-Path $env:USERPROFILE "LNM_B7_Pilot"
$runDir = Join-Path $userRoot ("run_" + $stamp)
if (Test-Path $runDir) { $runDir = $runDir + "_" + [guid]::NewGuid().ToString("N").Substring(0, 6) }   # khong bao gio ghi de
$resultsDir = Join-Path $runDir "results_b7"
try { New-Item -ItemType Directory -Force $resultsDir | Out-Null } catch { Write-Host "Khong tao duoc thu muc kiem thu: $runDir ($($_.Exception.Message))"; exit 3 }
$logFile = Join-Path $resultsDir "pilot_launcher_log.txt"
function Log([string]$m) { $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m; Write-Host $line; Add-Content -Path $logFile -Value $line -Encoding UTF8 }
function Stop-Pilot([string]$why, [int]$code) {
    Log ("DUNG: " + $why)
    Log ("Nhat ky: " + $logFile)
    Write-Host ""
    Write-Host "Thu muc ket qua (gui lai nguyen thu muc nay): $resultsDir"
    exit $code
}

Log "=== LNM B7 Windows Pilot - bat dau ==="
Log ("Script: " + $MyInvocation.MyCommand.Path)
Log ("Tien trinh: PowerShell " + $PSVersionTable.PSVersion.ToString() + "; user=" + $env:USERNAME + "; may=" + $env:COMPUTERNAME)
try { Log ("SHA256 cua script nay: " + (Get-FileHash -Algorithm SHA256 $MyInvocation.MyCommand.Path).Hash.ToLower()) } catch { }

# --- Quyen: phai la nguoi dung thuong
$isAdmin = $false
try { $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) } catch { }
Log ("Dang chay voi quyen Administrator (da nang quyen): " + $isAdmin)
if ($isAdmin -and -not $AllowElevated) { Stop-Pilot "Dang chay voi quyen Administrator. Kiem thu pilot phai chay bang tai khoan/phien nguoi dung thuong. Mo PowerShell thuong (khong 'Run as administrator') roi chay lai. (Muon bo qua: them -AllowElevated, ket qua se ghi 'elevated'.)" 3 }

# --- Thong tin moi truong
try {
    $os = Get-CimInstance Win32_OperatingSystem
    Log ("Windows: " + $os.Caption + " | version " + $os.Version + " | build " + $os.BuildNumber + " | " + $os.OSArchitecture)
} catch { Log ("Khong doc duoc thong tin Windows: " + $_.Exception.Message) }

# --- Tim goi ZIP, chi nhan ban dung hash
$searchDirs = New-Object System.Collections.ArrayList
$scriptDir = $PSScriptRoot
if (-not $scriptDir) { $scriptDir = (Get-Location).Path }
foreach ($d in @($scriptDir, (Split-Path $scriptDir -Parent), (Get-Location).Path,
        (Join-Path $env:USERPROFILE "Downloads"), [Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("MyDocuments"), $userRoot)) {
    if ($d -and (Test-Path $d) -and ($searchDirs -notcontains $d)) { [void]$searchDirs.Add($d) }
}
$candidates = New-Object System.Collections.ArrayList
if ($ZipPath -ne "") { if (Test-Path -LiteralPath $ZipPath -PathType Leaf) { [void]$candidates.Add((Resolve-Path -LiteralPath $ZipPath).Path) } else { Log "-ZipPath khong ton tai: $ZipPath" } }
else {
    foreach ($d in $searchDirs) {
        Log ("Tim trong: " + $d)
        # thu muc nay va 2 cap con (tranh quet ca o dia)
        Get-ChildItem -Path $d -Filter "LNM_B7_portable*.zip" -File -Depth 2 -ErrorAction SilentlyContinue | ForEach-Object { if ($candidates -notcontains $_.FullName) { [void]$candidates.Add($_.FullName) } }
    }
}
Log ("So ung vien ZIP tim thay: " + $candidates.Count)
$zip = $null
foreach ($c in $candidates) {
    $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $c).Hash.ToLower()
    if ($h -eq $ExpectedSha256) { Log ("  KHOP   " + $c); if (-not $zip) { $zip = $c } } else { Log ("  SAI HASH (bo qua) " + $c + "  sha256=" + $h) }
}
if (-not $zip) { Stop-Pilot ("Khong co file LNM_B7_portable.zip nao dung SHA256 " + $ExpectedSha256 + ". Dat goi dung vao Downloads/Desktop/Documents hoac thu muc script roi chay lai (hoac dung -ZipPath).") 3 }
Log ("Dung goi: " + $zip)

# --- Python: chi phat hien, khong cai/go/sua PATH
$pyOk = $true
$pyList = ""
try { $pyList = (& py -0 2>&1 | Out-String) } catch { $pyOk = $false }
if ($LASTEXITCODE -ne 0 -and $pyList -eq "") { $pyOk = $false }
if (-not $pyOk -or $pyList -match "not recognized|No installed Python|Python was not found") { Stop-Pilot "Khong tim thay Python Launcher (py) hoac khong co Python da cai. Script khong tu cai Python. Cai Python 3.9+ (64-bit, kem 'py launcher') roi chay lai. Hang muc Windows = NOT TESTED." 3 }
Log ("py -0:" + [Environment]::NewLine + $pyList)
if ($PyLauncherVersion -eq "") {
    $vers = @()
    foreach ($m in [regex]::Matches($pyList, '(?m)-(?:V:)?(\d+\.\d+)')) { $vers += $m.Groups[1].Value }
    $vers = $vers | Select-Object -Unique
    if ($vers -contains "3.9") { $PyLauncherVersion = "3.9" }
    else {
        $ok = $vers | Where-Object { [version]$_ -ge [version]"3.9" } | Sort-Object { [version]$_ } | Select-Object -First 1
        if ($ok) { $PyLauncherVersion = $ok }
    }
}
if ($PyLauncherVersion -notmatch '^\d+\.\d+$') { Stop-Pilot "Khong co Python 3.9 tro len. Cai Python 3.9+ roi chay lai." 3 }
$pyv = (& py ("-" + $PyLauncherVersion) --version 2>&1 | Out-String).Trim()
Log ("Python se dung: py -" + $PyLauncherVersion + "  ->  " + $pyv)

# --- Cong: chon cong localhost chua ai dung (chi thu 127.0.0.1)
function Test-PortOpen([int]$p) {
    $c = New-Object System.Net.Sockets.TcpClient
    try { $iar = $c.BeginConnect("127.0.0.1", $p, $null, $null); $r = $iar.AsyncWaitHandle.WaitOne(300) -and $c.Connected; return $r } catch { return $false } finally { $c.Close() }
}
$tries = 0
while ((Test-PortOpen $Port) -and $tries -lt 20) { Log ("Cong " + $Port + " dang co chuong trinh khac lang nghe; thu cong ke tiep"); $Port++; $tries++ }
if (Test-PortOpen $Port) { Stop-Pilot "Khong tim duoc cong trong tu 18765 den 18785." 3 }
Log ("Cong kiem thu: " + $Port)

# --- Sao chep ZIP (ban sao; ZIP goc khong bi sua), bo Mark-of-the-Web tren BAN SAO, giai nen
$zipCopy = Join-Path $runDir "LNM_B7_portable.zip"
Copy-Item -LiteralPath $zip -Destination $zipCopy
try { Unblock-File -LiteralPath $zipCopy } catch { Log ("Unblock-File ban sao khong thanh cong: " + $_.Exception.Message) }
$copyHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $zipCopy).Hash.ToLower()
Log ("SHA256 ban sao trong thu muc kiem thu: " + $copyHash)
if ($copyHash -ne $ExpectedSha256) { Stop-Pilot "Ban sao ZIP khong khop hash." 3 }
$extractDir = Join-Path $runDir "Phần mềm LNM thử"
try { Expand-Archive -LiteralPath $zipCopy -DestinationPath $extractDir } catch { Stop-Pilot ("Giai nen that bai: " + $_.Exception.Message) 3 }

# --- Tu tim run_lnm.bat de xac dinh thu muc goc
$bats = @(Get-ChildItem -Path $extractDir -Filter "run_lnm.bat" -File -Recurse -ErrorAction SilentlyContinue)
Log ("run_lnm.bat tim thay: " + $bats.Count)
if ($bats.Count -ne 1) { Stop-Pilot ("Mong doi dung 1 run_lnm.bat, thay " + $bats.Count + ". Cau truc goi bat thuong.") 3 }
$appRoot = $bats[0].DirectoryName
Log ("Thu muc goc ung dung: " + $appRoot)
$needed = @("run_lnm.bat", "lnm_ui\__main__.py", "lnm_ui\static\app.js", "lnm\core\config.py", "fixtures\discovery_scans_10_99_0_0_24.json", "tools\run_b7_windows_tests.ps1",
            "tools\b7_e2e_smoke.py", "tools\lnm_data_backup.py", "B7_RUNBOOK.md", "SHA256SUMS.txt")
$missing = @($needed | Where-Object { -not (Test-Path -LiteralPath (Join-Path $appRoot $_)) })
if ($missing.Count -gt 0) { Stop-Pilot ("Thieu file can thiet: " + ($missing -join ", ")) 3 }
Log "Du file can thiet."
# Doi chieu SHA256SUMS.txt trong goi
$bad = 0
foreach ($line in (Get-Content -Encoding UTF8 (Join-Path $appRoot "SHA256SUMS.txt"))) {
    if ($line -match '^([0-9a-f]{64})\s+(.+)$') {
        $p = Join-Path $appRoot ($Matches[2] -replace '/', '\')
        if (-not (Test-Path -LiteralPath $p)) { $bad++; Log ("  THIEU: " + $Matches[2]) }
        elseif ((Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash.ToLower() -ne $Matches[1]) { $bad++; Log ("  SAI HASH: " + $Matches[2]) }
    }
}
if ($bad -gt 0) { Stop-Pilot ("Tinh toan ven noi dung goi that bai: " + $bad + " tep") 3 }
Log "Tinh toan ven noi dung goi (SHA256SUMS.txt): OK"

# --- Goi script kiem thu (tien trinh con; chinh sach Bypass chi trong tien trinh con)
$testScript = Join-Path $appRoot "tools\run_b7_windows_tests.ps1"
$childLog = Join-Path $resultsDir "run_b7_windows_tests_console.txt"
Log ("Chay: " + $testScript)
$argList = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $testScript, "-PackageZip", $zipCopy, "-ExpectedSha256", $ExpectedSha256,
             "-PyLauncherVersion", $PyLauncherVersion, "-Port", "$Port", "-ResultsDir", $resultsDir, "-WorkDir", (Join-Path $runDir "work"))
Push-Location $appRoot
& powershell.exe @argList 2>&1 | Tee-Object -FilePath $childLog
$code = $LASTEXITCODE
Pop-Location
Log ("Ma thoat script kiem thu: " + $code)

# --- Tong hop
$resFile = Join-Path $resultsDir ("b7_windows_results_py" + $PyLauncherVersion + ".json")
$pass = 0; $fail = 0; $nt = 0
if (Test-Path $resFile) {
    $r = Get-Content -Raw -Encoding UTF8 $resFile | ConvertFrom-Json
    $pass = @($r | Where-Object { $_.status -eq "PASS" }).Count; $fail = @($r | Where-Object { $_.status -eq "FAIL" }).Count; $nt = @($r | Where-Object { $_.status -eq "NOT TESTED" }).Count
    Log ("TONG KET TU DONG: PASS=" + $pass + " FAIL=" + $fail + " NOT TESTED=" + $nt)
} else { Log "Khong thay tep ket qua JSON: script kiem thu co the da dung som. Xem run_b7_windows_tests_console.txt" }
$sum = @(
    "LNM B7 Windows Pilot - thoi gian: $stamp",
    "Windows: $($os.Caption) $($os.Version) build $($os.BuildNumber) $($os.OSArchitecture)",
    "Python: $pyv (py -$PyLauncherVersion)",
    "Nguoi dung: $env:USERNAME; Administrator=$isAdmin",
    "ZIP goc: $zip",
    "SHA256 ZIP: $copyHash",
    "Thu muc goc ung dung: $appRoot",
    "Cong: $Port",
    "Ma thoat script kiem thu: $code",
    "PASS=$pass FAIL=$fail NOT TESTED=$nt",
    "Viec CON LAI lam thu cong (ghi tay vao tep nay): D1 chay run_lnm.bat bang Standard User + luong giao dien; D6 khong co Python (xem B7_RUNBOOK.md).",
    "Gui lai nguyen thu muc: $resultsDir")
$sum | Out-File -Encoding UTF8 (Join-Path $resultsDir "PILOT_SUMMARY.txt")
Write-Host ""
Write-Host "=============================================================="
$sum | ForEach-Object { Write-Host $_ }
Write-Host "=============================================================="
if ($code -eq 0 -and $fail -eq 0) { exit 0 } elseif ($fail -gt 0) { exit 1 } else { exit 3 }
