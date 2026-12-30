# v10 训练看门狗（文件活跃度驱动 + 收尾免杀）
$root = "D:\MOD\LCEDA-PILOT"
$py = "D:\MOD\text\.venv\Scripts\python.exe"
$adapter = "$root\artifacts\lceda_adapter_v10"
$prog = "$adapter\progress.json"
$report = "$root\runs\v10_train_report.json"
$log = "$root\runs\train_v10.log"
$err = "$root\runs\train_v10.err"
$lossF = "$root\runs\train_v4_loss.jsonl"
$watchLog = "$root\runs\v10_watch.log"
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
        # 训练步日志（每 10 步一次）也算活跃；收尾探针阶段 progress 会被删，用 loss 文件兜底
        $finishing = $false
        if (Test-Path $log) {
            $head = Get-Content $log -TotalCount 20 -Encoding utf8
            $m2 = $head | Select-String -Pattern 'samples=\d+ epochs=\d+ steps=(\d+)' | Select-Object -First 1
            if ($m2) {
                $total = [int]$m2.Matches[0].Groups[1].Value
                if (Test-Path $lossF) {
                    $tail = Get-Content $lossF -Tail 1
                    try { $lastStep = [int]((ConvertFrom-Json $tail).step) } catch { $lastStep = 0 }
                    if ($lastStep -ge $total) { $finishing = $true }
                }
            }
        }
        if ($finishing) { continue }   # 已跑完全部步数，正在 probe/写报告，别杀

        $stuck = ((Get-Date) - $last).TotalSeconds
        if ($stuck -gt $stallSec) {
            Add-Content $watchLog "$(Get-Date -Format HH:mm:ss) STALL ${stuck}s -> restart from checkpoint"
            break
        }
    }
}
Add-Content $watchLog "$(Get-Date -Format HH:mm:ss) DONE report ready"
