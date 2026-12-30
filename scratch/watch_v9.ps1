# v9 训练看门狗：GPU 偶发卡死（util 100% 但 step 停在 checkpoint 上不动）时自动杀掉并从断点续训，直到产出最终 report
$root = "D:\MOD\LCEDA-PILOT"
$py = "D:\MOD\text\.venv\Scripts\python.exe"
$adapter = "$root\artifacts\lceda_adapter_v9"
$prog = "$adapter\progress.json"
$report = "$root\runs\v9_train_report.json"
$env:LCEDA_ADAPTER = $adapter
$env:LCEDA_REPORT = $report
$env:LCEDA_MAX_LEN = "1280"
$env:LCEDA_RESUME = "1"
$env:PYTHONUNBUFFERED = "1"
$stallSec = 170
$watchLog = "$root\runs\v9_watch.log"

if (Test-Path $report) { Remove-Item $report -Force }

function Get-Trainer {
    # 沙箱里 CIM 查询不可靠，直接按进程名查（venv 启动后子进程名为 python3.13）
    Get-Process python3.13 -ErrorAction SilentlyContinue
}

$launchTime = $null
$lastLaunch = Get-Date "2000-01-01"
while (-not (Test-Path $report)) {
    $p = Get-Trainer
    if (-not $p -and ((Get-Date) - $lastLaunch).TotalSeconds -gt 100) {
        $p = Start-Process -FilePath $py -ArgumentList "train_lceda_v4.py" -WorkingDirectory $root -PassThru `
            -RedirectStandardOutput "$root\runs\train_v9.log" -RedirectStandardError "$root\runs\train_v9.err"
        $launchTime = Get-Date
        $lastLaunch = $launchTime
        Add-Content $watchLog "$(Get-Date -Format HH:mm:ss) launched pid=$($p.Id)"
    }
    else {
        if ($null -eq $launchTime) { $launchTime = Get-Date }
        $last = if (Test-Path $prog) { (Get-Item $prog).LastWriteTime } else { $launchTime }
        if ($last -lt $launchTime) { $last = $launchTime }
        $stuck = ((Get-Date) - $last).TotalSeconds
        if ($stuck -gt $stallSec) {
            Add-Content $watchLog "$(Get-Date -Format HH:mm:ss) STALL ${stuck}s -> kill & resume"
            Get-Process python3.13, python -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
            Start-Sleep 5
            $launchTime = $null
        }
    }
    Start-Sleep 15
}
Add-Content $watchLog "$(Get-Date -Format HH:mm:ss) DONE report ready"
