# -*- coding: utf-8 -*-
"""以完全脱离当前控制台的独立进程组启动通宵总控，立即返回 PID。"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
log_dir = ROOT / "scratch" / "overnight_logs"
log_dir.mkdir(parents=True, exist_ok=True)
out = open(log_dir / "master_stdout.log", "a", encoding="utf-8")
err = open(log_dir / "master_stderr.log", "a", encoding="utf-8")

p = subprocess.Popen(
    [sys.executable, str(ROOT / "scratch" / "overnight_master.py")],
    cwd=str(ROOT),
    stdout=out, stderr=err, stdin=subprocess.DEVNULL,
    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
    close_fds=True,
)
print("STARTED_PID", p.pid)
