import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
log_dir = ROOT / "scratch/train_logs"
log_dir.mkdir(parents=True, exist_ok=True)
out_f = open(log_dir / "formal_train_v1.out.log", "w", encoding="utf-8")
err_f = open(log_dir / "formal_train_v1.err.log", "w", encoding="utf-8")

env = os.environ.copy()
env["LCEDA_TRAIN_MAX_MINUTES"] = "40"
env["LCEDA_TOKEN_BUDGET"] = "1800"
env["PYTHONUNBUFFERED"] = "1"

cmd = [
    sys.executable, str(ROOT / "train_qwen3vl4b_qlora.py"),
    "--steps", "160", "--grad-accum", "4", "--lr", "1e-4",
    "--out", str(ROOT / "artifacts/lceda_4b_mix_v1"),
]
p = subprocess.Popen(
    cmd, cwd=str(ROOT), env=env,
    stdout=out_f, stderr=err_f, stdin=subprocess.DEVNULL,
    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
    close_fds=True,
)
(ROOT / "runs/formal_train_v1_pid.json").write_text(json.dumps({"pid": p.pid, "startedAt": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
print("LAUNCHED_DETACHED_PID", p.pid)
