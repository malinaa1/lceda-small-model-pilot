# v9 训练看门狗 v3（不依赖进程枚举，纯文件活跃度判断）
# 规则：progress.json 是训练脚本每 10 步自己写的断点；若它（或日志）超过 200s 没动，就杀干净 python 再从断点续训。
# 产出 runs\v9_train_report.json 即退出。全程单实例：每次拉起前先 taskkill 清场。
$root = "D:\MOD\LCEDA-PILOT"
$py = "D:\MOD\text\.venv\Scripts\python.exe"
$adapter = "$root\artifacts\lceda_adapter_v9"
$prog = "$adapter\progress.json"
$report = "$root\runs\v9_train_report.json"
$log = "$root\runs\train_v9.log"
$err = "$root\runs\train_v9.err"
$watchLog = "$root\runs\v9_watch.log"
$env:LCEDA_ADAPTER = $adapter
$env:LCEDA_REPORT = $report
$env:LCEDA_MAX_LEN = "1280"
$env:LCEDA_RESUME = "1"
$env:PYTHONUNBUFFERED = "1"
$stallSec = 260

function Kill-Py {
    & taskkill /F /IM python3.13.exe /T 2>$null | Out-Null
    & taskkill /F /IM python.exe /T 2>$null | Out-Null
}

if (Test-Path $report) { Remove-Item $report -Force }

while (-not (Test-Path $report)) {
    Kill-Py
    Start-Sleep 4
    $p = Start-Process -FilePath $py -ArgumentList "train_lceda_v4.py" -WorkingDirectory $root -PassThru `
        -RedirectStandardOutput $log -RedirectStandardError $err
    $launch = Get-Date
    Add-Content $watchLog "$(Get-Date -Format HH:mm:ss) launched pid=$($p.Id)"
    while ($true) {
        Start-Sleep 10
        if (Test-Path $report) { break }
        $last = $launch
        if (Test-Path $prog) { $m = (Get-Item $prog).LastWriteTime; if ($m -gt $last) { $last = $m } }
        $stuck = ((Get-Date) - $last).TotalSeconds
        if ($stuck -gt $stallSec) {
            Add-Content $watchLog "$(Get-Date -Format HH:mm:ss) STALL ${stuck}s -> restart from checkpoint"
            break
        }
    }
}
Add-Content $watchLog "$(Get-Date -Format HH:mm:ss) DONE report ready"
