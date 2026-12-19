"""Toc do card mang cua CHINH may nay (Windows): toc do lien ket va luu luong trong 3 giay. Lenh co dinh, chi doc."""
import json
import subprocess

PS = """$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8
$a=@(Get-NetAdapter -Physical | Where-Object Status -eq 'Up'); $s=@{}
foreach($n in $a){$s[$n.Name]=Get-NetAdapterStatistics -Name $n.Name}
$w=[Diagnostics.Stopwatch]::StartNew(); Start-Sleep -Seconds 3
$r=@(foreach($n in $a){$e=Get-NetAdapterStatistics -Name $n.Name; $t=$w.Elapsed.TotalSeconds
[pscustomobject]@{name=$n.Name; desc=$n.InterfaceDescription; link_down=$n.ReceiveLinkSpeed/1e6; link_up=$n.TransmitLinkSpeed/1e6
down=($e.ReceivedBytes-$s[$n.Name].ReceivedBytes)*8/1e6/$t; up=($e.SentBytes-$s[$n.Name].SentBytes)*8/1e6/$t}})
ConvertTo-Json -InputObject $r -Compress"""


def read_adapters():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS], capture_output=True, timeout=40)
    except subprocess.TimeoutExpired:
        raise OSError("qua thoi gian")
    if r.returncode != 0:
        raise OSError("powershell loi")
    return r.stdout.decode("utf-8-sig", "replace")


def measure(reader=read_adapters):
    try:
        data = json.loads(reader())
        return {"adapters": [{"name": str(d["name"]), "desc": str(d["desc"]),
                              **{k: round(float(d[k]), 2) for k in ("link_down", "link_up", "down", "up")}} for d in data]}
    except (ValueError, KeyError, TypeError):
        raise OSError("khong doc duoc ket qua")
