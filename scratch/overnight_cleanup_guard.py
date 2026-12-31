import datetime as dt
import subprocess
import time

target = dt.datetime(2027, 1, 1, 8, 32, 0)
while dt.datetime.now() < target:
    time.sleep(30)

ps = subprocess.run(["powershell", "-NoProfile", "-Command",
                     "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*overnight_master.py*' -and $_.Name -like 'python*' } | Measure-Object | Select-Object -ExpandProperty Count"],
                    capture_output=True, text=True, timeout=30)
try:
    mcnt = int((ps.stdout or "0").strip() or "0")
except Exception:
    mcnt = 1

if mcnt == 0:
    ps2 = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*night_dataset_worker.py*' -and $_.Name -like 'python*' } | Select-Object -ExpandProperty ProcessId -Unique"],
                         capture_output=True, text=True, timeout=30)
    pids = sorted({int(x.strip()) for x in (ps2.stdout or "").split() if x.strip().isdigit()})
    # 先杀子 pid 再杀父 pid（一次调用 /T 已递归整棵树，去重后循环调用幂等）
    for pid in pids:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=20)
        except Exception:
            pass
