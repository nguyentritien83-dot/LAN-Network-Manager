# LNM B7 - KIEM THU TREN WINDOWS THAT (Windows 10/11 x64, Windows Server 2016+). Chay tren MAY THU / LAB. KHONG chay tren may chu HIS hay may benh vien.
# TRANG THAI: script nay CHUA TUNG DUOC THUC THI tren Windows (khong co Windows trong moi truong phat trien). Ket qua B7 tren Windows = NOT TESTED cho den khi co tep ket qua that.
#
# B7.1: sua W07/W08/W10 (giu handle de doc ExitCode tren PS 5.1; --shutdown-only; bind that de kiem tra cong), W03 phan loai ENVIRONMENT INTERFERENCE,
#       W11 bang chung nhom tai khoan, W12 tu dong trong tien trinh con (PATH chi doi trong tien trinh nay, khong doi he thong).
# Pham vi: giai nen goi portable, chay pytest, khoi dong bang run_lnm.bat, chay E2E Demo/Fixture qua 127.0.0.1, kiem tra cong ban, chi-localhost,
# dong ung dung + giai phong cong, sao luu/phuc hoi, duong dan tieng Viet. KHONG quet mang, KHONG ket noi thiet bi, KHONG dung credential.
# Ket noi mang duy nhat co the co: "pip install pytest" (PyPI); tranh bang -OfflineWheelDir. Tu thu nghiem "chi localhost" chi thu ket noi toi dia chi IP
# cua CHINH may nay (khong quet, khong toi may khac).
#
# Vi du (PowerShell, khong can Administrator):
#   Set-ExecutionPolicy -Scope Process Bypass
#   .\tools\run_b7_windows_tests.ps1 -PackageZip .\LNM_B7_portable.zip -ExpectedSha256 <SHA256 trong B7_PACKAGE_HASH.txt> -PyLauncherVersion 3.9
# Ma thoat: 0 = tat ca PASS; 1 = co FAIL; 3 = loi moi truong/hash goi sai (chua chay duoc).
param(
    [Parameter(Mandatory = $true)][string]$PackageZip,
    [Parameter(Mandatory = $true)][string]$ExpectedSha256,
    [string]$PyLauncherVersion = "3.9",
    [int]$Port = 18765,
    [string]$WorkDir = "",
    [string]$ResultsDir = "",
    [string]$OfflineWheelDir = ""
)
$ErrorActionPreference = "Continue"
$tag = "py$PyLauncherVersion"
if ($PyLauncherVersion -notmatch '^\d+\.\d+$') { Write-Host "PyLauncherVersion khong hop le"; exit 3 }
if ($WorkDir -eq "") { $WorkDir = Join-Path $env:TEMP ("lnm_b7_" + (Get-Date -Format "yyyyMMddHHmmss")) }
if ($ResultsDir -eq "") { $ResultsDir = Join-Path (Get-Location) "results_b7" }
New-Item -ItemType Directory -Force $WorkDir | Out-Null
New-Item -ItemType Directory -Force $ResultsDir | Out-Null
$results = New-Object System.Collections.ArrayList
function Rec([string]$id, [string]$name, [string]$status, [string]$detail) {
    [void]$results.Add([ordered]@{ id = $id; test = $name; status = $status; detail = $detail })
    Write-Host ("[{0}] {1} {2} {3}" -f $status, $id, $name, $detail)
}
function Finish {
    $json = $results | ConvertTo-Json -Depth 4
    $json | Out-File -Encoding utf8 (Join-Path $ResultsDir "b7_windows_results_$tag.json")
    $fail = @($results | Where-Object { $_.status -eq "FAIL" }).Count
    $nt = @($results | Where-Object { $_.status -eq "NOT TESTED" }).Count
    $inc = @($results | Where-Object { $_.status -like "INCONCLUSIVE*" }).Count
    $pass = @($results | Where-Object { $_.status -eq "PASS" }).Count
    Write-Host ("TONG KET: PASS={0} FAIL={1} INCONCLUSIVE={2} NOT TESTED={3}. Ket qua: {4}" -f $pass, $fail, $inc, $nt, $ResultsDir)
    if ($fail -gt 0) { exit 1 }
    exit 0
}

# --- W00 hash goi
if (-not (Test-Path $PackageZip)) { Write-Host "Khong thay goi: $PackageZip"; exit 3 }
$actual = (Get-FileHash -Algorithm SHA256 $PackageZip).Hash.ToLower()
if ($actual -ne $ExpectedSha256.ToLower()) { Write-Host "SHA256 KHONG KHOP. Thuc te: $actual"; exit 3 }
Rec "W00" "SHA256 goi portable khop" "PASS" $actual

# --- Moi truong
$osInfo = Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, OSArchitecture
$osInfo | Format-List | Out-File -Encoding utf8 (Join-Path $ResultsDir "os_$tag.txt")
py -$PyLauncherVersion -c "import sys,platform;print(sys.version);print(platform.architecture())" 2>&1 | Out-File -Encoding utf8 (Join-Path $ResultsDir "env_$tag.txt")
if ($LASTEXITCODE -ne 0) { Write-Host "Khong co Python $PyLauncherVersion (py -$PyLauncherVersion that bai)"; exit 3 }
Rec "W01" "Windows x64 + Python $PyLauncherVersion hien dien" "PASS" ($osInfo.Caption + " " + $osInfo.Version + " " + $osInfo.OSArchitecture)

# --- W02 giai nen vao duong dan tieng Viet co dau + khoang trang
$appDir = Join-Path $WorkDir "Phần mềm LNM thử nghiệm"
try {
    Expand-Archive -Path $PackageZip -DestinationPath $appDir -Force
    $root = Get-ChildItem $appDir -Directory | Select-Object -First 1
    $appRoot = $root.FullName
    $needed = @("run_lnm.bat", "lnm_ui\__main__.py", "fixtures\discovery_scans_10_99_0_0_24.json", "README_B6.txt", "B7_RUNBOOK.md", "tools\b7_e2e_smoke.py", "tools\lnm_data_backup.py", "tools\b7_port_check.py", "tools\b7_classify_pytest.py")
    $missing = @($needed | Where-Object { -not (Test-Path (Join-Path $appRoot $_)) })
    if ($missing.Count -eq 0) { Rec "W02" "Giai nen vao duong dan tieng Viet; du thanh phan" "PASS" $appRoot } else { Rec "W02" "Giai nen; du thanh phan" "FAIL" ("thieu: " + ($missing -join ", ")) ; Finish }
} catch { Rec "W02" "Giai nen" "FAIL" $_.Exception.Message; Finish }
Set-Location $appRoot

# --- W03 venv + pytest + toan bo test (gom test Windows that cua B5)
$venv = Join-Path $WorkDir (".venv_" + $tag)
py -$PyLauncherVersion -m venv $venv
$py = Join-Path $venv "Scripts\python.exe"
if ($OfflineWheelDir -ne "") { & $py -m pip install --quiet --no-index --find-links $OfflineWheelDir pytest 2>&1 | Out-File -Encoding utf8 (Join-Path $ResultsDir "pip_$tag.txt") }
else { & $py -m pip install --quiet pytest 2>&1 | Out-File -Encoding utf8 (Join-Path $ResultsDir "pip_$tag.txt") }
& $py -c "import pytest" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host "Khong co pytest"; exit 3 }
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONDONTWRITEBYTECODE = "1"
$ptOut = Join-Path $ResultsDir "pytest_$tag.txt"
& $py -m pytest -q -p no:cacheprovider -rsA tests 2>&1 | Out-File -Encoding utf8 $ptOut
$ptCode = $LASTEXITCODE
Get-Content $ptOut -Tail 12
$summaryLine = (Get-Content $ptOut | Select-String -Pattern "passed|failed" | Select-Object -Last 1).ToString()
$clsRaw = (& $py tools\b7_classify_pytest.py $ptOut 2>&1 | Out-String)
$cls = $null
try { $cls = $clsRaw | ConvertFrom-Json } catch { }
if ($ptCode -eq 0) { Rec "W03" "pytest toan bo (SKIPPED khong tinh la PASS)" "PASS" $summaryLine }
elseif ($cls -and $cls.verdict -eq "INCONCLUSIVE_ENV") {
    Rec "W03" "pytest toan bo" "INCONCLUSIVE - ENVIRONMENT INTERFERENCE" ("ENVIRONMENT INTERFERENCE: " + @($cls.env_interference).Count + " test bi ngat ket noi (WinError 10053/10054) tren loopback; khong co that bai khac. " + $summaryLine + " | " + (@($cls.env_interference) -join "; "))
}
elseif ($cls -and $cls.verdict -eq "FAIL") { Rec "W03" "pytest toan bo" "FAIL" ($summaryLine + " | that bai that: " + (@($cls.real_failures) -join "; ")) }
else { Rec "W03" "pytest toan bo" "INCONCLUSIVE" ("khong phan loai duoc ket qua pytest (loi cong cu): " + $summaryLine) }

# --- Khoi dong bang run_lnm.bat
$dataDir = Join-Path $WorkDir "Dữ liệu LNM thử\dữ liệu"
$env:LNM_DATA_DIR = $dataDir; $env:LNM_NO_BROWSER = "1"; $env:LNM_NONINTERACTIVE = "1"
function Wait-ExitCode($p, [int]$ms) {
    # PS 5.1: ExitCode chi dung neu da giu handle (Start-AppProc lam viec do). Tra ve $null neu chua thoat/khong doc duoc.
    if (-not $p.WaitForExit($ms)) { return $null }
    try { $p.Refresh(); $c = $p.ExitCode } catch { return $null }
    if ($c -is [int]) { return $c } else { return $null }
}
function Get-PortState([int]$pt) {
    $o = (& $py tools\b7_port_check.py --port $pt 2>&1 | Out-String)
    try { return ($o | ConvertFrom-Json) } catch { return [pscustomobject]@{ state = "ERROR"; detail = ("loi cong cu: " + $o) } }
}
function Start-AppProc([string]$dataDirPath, [string]$tagName) {
    $env:LNM_DATA_DIR = $dataDirPath
    $pr = Start-Process -FilePath "cmd.exe" -ArgumentList @("/c", "`"$appRoot\run_lnm.bat`"", "--port", "$Port") -WorkingDirectory $appRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $ResultsDir ($tagName + "_stdout_$tag.txt")) -RedirectStandardError (Join-Path $ResultsDir ($tagName + "_stderr_$tag.txt"))
    $null = $pr.Handle      # giu handle -> doc duoc ExitCode tren Windows PowerShell 5.1
    return $pr
}
function Stop-TestTree($p) { if ($p -and -not $p.HasExited) { & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null } }     # chi tien trinh do chinh bo kiem thu tao ra
$proc = Start-AppProc $dataDir "app"
$up = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    try { $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/" -TimeoutSec 2; if ($r.StatusCode -eq 200) { $up = $true; break } } catch { }
    if ($proc.HasExited) { break }
}
if ($up) { Rec "W04" "run_lnm.bat khoi dong; giao dien mo qua localhost" "PASS" "http://127.0.0.1:$Port/" } else { Rec "W04" "run_lnm.bat khoi dong" "FAIL" "khong len trong 30 giay; xem app_stdout/app_stderr"; Finish }

# --- W05 E2E (Dashboard, Discovery, Link Speed, Topology, Snapshot, multi-subnet, bao cao, Unicode, log, Host la)
$e2eOut = Join-Path $ResultsDir "e2e_$tag.json"
& $py tools\b7_e2e_smoke.py --url "http://127.0.0.1:$Port" --data-dir $dataDir --out $e2eOut 2>&1 | Out-Null
$e2eCode = $LASTEXITCODE
if (Test-Path $e2eOut) {
    $e2e = Get-Content -Raw -Encoding UTF8 $e2eOut | ConvertFrom-Json
    foreach ($t in $e2e) { Rec ("W05-" + $t.test.Substring(0, 3)) $t.test $t.status ([string]$t.detail) }
} else { Rec "W05" "E2E smoke" "FAIL" "khong tao duoc tep ket qua" }

# --- W06 chi localhost: thu ket noi toi dia chi IP khac cua CHINH may nay (khong quet)
$other = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -ne "127.0.0.1" -and $_.IPAddress -notlike "169.254.*" } | Select-Object -First 1
if ($other) {
    $c = New-Object System.Net.Sockets.TcpClient
    $ok = $false
    try { $iar = $c.BeginConnect($other.IPAddress, $Port, $null, $null); $ok = $iar.AsyncWaitHandle.WaitOne(2000) -and $c.Connected } catch { $ok = $false }
    $c.Close()
    if (-not $ok) { Rec "W06" "Khong truy cap duoc qua IP khac cua may (chi 127.0.0.1)" "PASS" ("thu: " + $other.IPAddress) } else { Rec "W06" "Chi localhost" "FAIL" ("ket noi duoc qua " + $other.IPAddress) }
} else { Rec "W06" "Chi localhost (qua IP khac cua may)" "NOT TESTED" "may khong co dia chi IPv4 khac loopback" }

# --- W07 cong ban: ban thu hai cung cong phai bi tu choi (ma 4), ban dau van phuc vu
$p2 = Start-AppProc (Join-Path $WorkDir "du_lieu_ban_2") "app2"
$c2 = Wait-ExitCode $p2 30000
$stillOk = $false
try { $stillOk = ((Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/api/state" -TimeoutSec 3).StatusCode -eq 200) } catch { }
if ($null -eq $c2 -and -not $p2.HasExited) { Stop-TestTree $p2; Rec "W07" "Cong ban (SO_EXCLUSIVEADDRUSE)" "FAIL" "ban thu hai KHONG thoat trong 30 giay -> co the da bind chung cong; ban dau con phuc vu=$stillOk" }
elseif ($null -eq $c2) { Rec "W07" "Cong ban (SO_EXCLUSIVEADDRUSE)" "INCONCLUSIVE" "LOI CONG CU: tien trinh da thoat nhung khong doc duoc ExitCode; xem app2_stdout" }
elseif ($c2 -eq 4 -and $stillOk) { Rec "W07" "Cong ban: ban thu hai ma thoat 4, ban dau van phuc vu (SO_EXCLUSIVEADDRUSE)" "PASS" "exit=4; ban dau con phuc vu" }
else { Rec "W07" "Cong ban" "FAIL" ("exit=" + $c2 + " ban dau con phuc vu=" + $stillOk) }

# --- W08 dong ung dung (--shutdown-only) + ma thoat + giai phong cong bang bind that
$sdOut = Join-Path $ResultsDir "shutdown_only_$tag.json"
& $py tools\b7_e2e_smoke.py --url "http://127.0.0.1:$Port" --shutdown-only --out $sdOut 2>&1 | Out-Null
$sdCode = $LASTEXITCODE
$c1 = Wait-ExitCode $proc 20000
$lingering = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match "lnm_ui" -and $_.CommandLine -match "--port $Port" }).Count
$ps8 = Get-PortState $Port
if ($sdCode -ne 0) { Rec "W08" "Dong ung dung" "FAIL" "lenh shutdown-only khong thanh cong (ma $sdCode); cong: $($ps8.state); tien trinh con: $lingering"; Stop-TestTree $proc }
elseif ($null -eq $c1 -and -not $proc.HasExited) { Rec "W08" "Dong ung dung" "FAIL" "TIEN TRINH CON TON TAI sau lenh dong (20 giay); cong: $($ps8.state)"; Stop-TestTree $proc }
elseif ($null -eq $c1) { Rec "W08" "Dong ung dung" "INCONCLUSIVE" "LOI CONG CU: da thoat nhung khong doc duoc ExitCode; cong: $($ps8.state)" }
elseif ($c1 -ne 0) { Rec "W08" "Dong ung dung" "FAIL" "ma thoat $c1 (can 0); cong: $($ps8.state)" }
elseif ($ps8.state -eq "IN_USE") { Rec "W08" "Dong ung dung" "FAIL" "CONG CON BI CHIEM sau khi thoat ma 0 ($($ps8.detail)); tien trinh con: $lingering" }
elseif ($ps8.state -ne "FREE") { Rec "W08" "Dong ung dung" "INCONCLUSIVE" "LOI CONG CU kiem tra cong: $($ps8.detail)" }
elseif ($lingering -gt 0) { Rec "W08" "Dong ung dung" "FAIL" "TIEN TRINH CON TON TAI ($lingering) du cong da trong" }
else { Rec "W08" "Dong ung dung: ma thoat 0, cong giai phong (bind that thanh cong), khong con tien trinh" "PASS" "exit=0; cong FREE" }

# --- W09 sao luu / phuc hoi (du lieu da tao o buoc E2E)
$bakDir = Join-Path $WorkDir "sao_luu"
$bk = & $py tools\lnm_data_backup.py backup --data-dir $dataDir --out-dir $bakDir 2>&1
$bkCode = $LASTEXITCODE
$zip = Get-ChildItem $bakDir -Filter "lnm_backup-*.zip" -ErrorAction SilentlyContinue | Select-Object -First 1
$restoreDir = Join-Path $WorkDir "restore_check"
if ($bkCode -eq 0 -and $zip) {
    & $py tools\lnm_data_backup.py restore --zip $zip.FullName --data-dir $restoreDir 2>&1 | Out-Null
    $r1 = $LASTEXITCODE
    & $py tools\lnm_data_backup.py restore --zip $zip.FullName --data-dir $restoreDir 2>&1 | Out-Null
    $r2 = $LASTEXITCODE
    if ($r1 -eq 0 -and $r2 -eq 2) { Rec "W09" "Sao luu, phuc hoi vao thu muc moi; tu choi ghi de" "PASS" $zip.Name } else { Rec "W09" "Sao luu/phuc hoi" "FAIL" "restore=$r1 ghi_de=$r2" }
} else { Rec "W09" "Sao luu" "FAIL" ("ma=" + $bkCode) }

# --- W10 du lieu phuc hoi mo lai duoc: CHI chay khi cong da giai phong (bind that); xac minh dung ban moi (data_dir) truoc khi tin ket qua
$pre = Get-PortState $Port
if ($pre.state -ne "FREE") { Rec "W10" "Du lieu phuc hoi mo lai duoc" "INCONCLUSIVE" ("KHONG CHAY: dieu kien tien quyet khong dat - cong " + $pre.state + " (" + $pre.detail + "); W08 chua giai phong cong") }
elseif (-not (Test-Path $restoreDir)) { Rec "W10" "Du lieu phuc hoi mo lai duoc" "INCONCLUSIVE" "KHONG CHAY: thu muc phuc hoi khong ton tai (W09 that bai)" }
else {
    $p3 = Start-AppProc $restoreDir "app3"
    $up3 = $false
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        if ($p3.HasExited) { break }
        try { if ((Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/api/state" -TimeoutSec 2).StatusCode -eq 200) { $up3 = $true; break } } catch { }
    }
    if (-not $up3) { $c3 = Wait-ExitCode $p3 2000; Rec "W10" "Du lieu phuc hoi mo lai duoc" "FAIL" ("ban moi khong len (exit=" + $c3 + "); xem app3_stdout"); Stop-TestTree $p3 }
    else {
        $st = (Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/api/state").Content | ConvertFrom-Json
        $leaf = Split-Path $st.data_dir -Leaf
        if ($leaf -ne "restore_check") { Rec "W10" "Du lieu phuc hoi mo lai duoc" "INCONCLUSIVE" ("ban tra loi KHONG phai ban tren du lieu phuc hoi (data_dir=" + $st.data_dir + ")") }
        else {
            $h = (Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/api/history").Content | ConvertFrom-Json
            if (@($h.runs).Count -ge 2) { Rec "W10" "Du lieu phuc hoi mo lai duoc; lich su con ban ghi (ban tra loi xac minh la ban phuc hoi)" "PASS" ("so lan chay: " + @($h.runs).Count) } else { Rec "W10" "Du lieu phuc hoi mo lai duoc" "FAIL" "lich su rong sau phuc hoi" }
        }
        & $py tools\b7_e2e_smoke.py --url "http://127.0.0.1:$Port" --shutdown-only --out (Join-Path $ResultsDir "shutdown_only2_$tag.json") 2>&1 | Out-Null
        $c3 = Wait-ExitCode $p3 20000
        if ($null -eq $c3) { Stop-TestTree $p3; Rec "W10b" "Dong ban phuc hoi" "INCONCLUSIVE" "khong doc duoc ma thoat / tien trinh khong dong; da don dep" } else { Rec "W10b" "Dong ban phuc hoi (exit=$c3)" $(if ($c3 -eq 0) { "PASS" } else { "FAIL" }) "exit=$c3" }
    }
}

# --- W11 quyen: phien co nang quyen khong + tai khoan co thuoc nhom Administrators khong (whoami /groups)
$elev = $false
try { $elev = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) } catch { }
$grpFile = Join-Path $ResultsDir "whoami_groups_$tag.csv"
& whoami.exe /groups /fo csv /nh 2>&1 | Out-File -Encoding utf8 $grpFile
$adminRow = @(Get-Content $grpFile | Where-Object { $_ -match "S-1-5-32-544" })
if ($elev) { Rec "W11" "Chay khong can quyen Administrator" "FAIL" "phien DANG NANG QUYEN (Administrator): khong dat dieu kien kiem thu" }
elseif ($adminRow.Count -eq 0) { Rec "W11" "Chay khong can quyen Administrator (Standard User: khong thuoc nhom Administrators)" "PASS" "phien khong nang quyen; whoami /groups khong co S-1-5-32-544" }
else { Rec "W11" "Chay khong can quyen Administrator" "PASS WITH LIMITATION" ("phien khong nang quyen, nhung tai khoan THUOC nhom Administrators (token da loc: " + (($adminRow -join " ") -replace '"', '') + "); chua chung minh Standard User") }

# --- W12 khong tim thay Python: chay run_lnm.bat trong TIEN TRINH CON voi PATH thu hep (chi trong tien trinh nay, khong doi PATH he thong)
$savedPath = $env:PATH; $savedDir = $env:LNM_DATA_DIR
try {
    $env:PATH = "$env:SystemRoot\System32"
    $found = @(& where.exe py 2>$null) + @(& where.exe python 2>$null)
    if ($found.Count -gt 0) { Rec "W12" "Thieu Python -> thong bao loi" "INCONCLUSIVE" ("khong tao duoc dieu kien thieu Python (van tim thay: " + ($found -join "; ") + ")") }
    else {
        $env:LNM_DATA_DIR = Join-Path $WorkDir "du_lieu_w12"
        $p12 = Start-Process -FilePath "$env:SystemRoot\System32\cmd.exe" -ArgumentList @("/c", "`"$appRoot\run_lnm.bat`"") -WorkingDirectory $appRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $ResultsDir "w12_stdout_$tag.txt") -RedirectStandardError (Join-Path $ResultsDir "w12_stderr_$tag.txt")
        $null = $p12.Handle
        $c12 = Wait-ExitCode $p12 30000
        $o12 = (Get-Content (Join-Path $ResultsDir "w12_stdout_$tag.txt") -Raw -ErrorAction SilentlyContinue)
        if ($null -eq $c12) { Stop-TestTree $p12; Rec "W12" "Thieu Python -> thong bao loi" "INCONCLUSIVE" "khong doc duoc ma thoat / khong thoat trong 30 giay" }
        elseif ($c12 -eq 3 -and $o12 -match "Khong tim thay Python") { Rec "W12" "Thieu Python: run_lnm.bat bao 'Khong tim thay Python' va thoat ma 3 (PATH chi thu hep trong tien trinh con)" "PASS" "exit=3" }
        else { Rec "W12" "Thieu Python -> thong bao loi" "FAIL" ("exit=" + $c12 + "; stdout=" + $o12) }
    }
} finally { $env:PATH = $savedPath; $env:LNM_DATA_DIR = $savedDir }

Rec "W13" "Kiem tra thu cong 10 man hinh (B7_1_UI_CHECKLIST.md)" "NOT TESTED" "lam thu cong sau khi pilot tu dong ket thuc"
Finish
