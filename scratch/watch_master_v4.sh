#!/usr/bin/env bash
# 看门狗（给 Claude 的 Monitor 用）：盯 master_pipeline_v4.py 的 phase 变化与进程存活。
# 输出一行 = 一次通知：
#   V4_PHASE <phase> alive=<0|1> <时间> <draw进度摘要>   —— 阶段切换
#   V4_COMPLETED                                        —— 正常走完（随后退出）
#   V4_NOT_RUNNING phase=<最后一个phase>                —— 进程没了但没完成（异常退出，需要接管）
cd "D:/MOD/LCEDA-PILOT" || exit 1
STATUS="reports/master_pipeline_v4_status.json"
PROG="reports/draw_traj_progress.json"

phase() { sed -n 's/.*"phase": "\([^"]*\)".*/\1/p' "$STATUS" 2>/dev/null | head -1; }

alive() {
  powershell -NoProfile -Command 'Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -like "*master_pipeline_v4.py*" -and $_.CommandLine -notlike "*Win32_Process*" } | Select-Object -First 1 -ExpandProperty ProcessId' 2>/dev/null | grep -cE '^[0-9]+'
}

last="__none__"
while true; do
  ph=$(phase)
  al=$(alive)
  if [ "$ph" != "$last" ]; then
    echo "V4_PHASE ${ph:-<none>} alive=${al} $(date +%H:%M:%S) $(tr -d '\n' < "$PROG" 2>/dev/null | head -c 200)"
    last="$ph"
  fi
  if [ "$ph" = "completed" ]; then
    echo "V4_COMPLETED $(date +%H:%M:%S)"
    exit 0
  fi
  if [ "$al" = "0" ]; then
    echo "V4_NOT_RUNNING phase=${ph:-<none>} $(date +%H:%M:%S)"
    exit 0
  fi
  sleep 20
done
