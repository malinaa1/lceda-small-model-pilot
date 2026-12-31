import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
log_dir = ROOT / "scratch/train_logs"
log_dir.mkdir(parents=True, exist_ok=True)
out = open(log_dir / "guard.out.log", "w", encoding="utf-8")
err = open(log_dir / "guard.err.log", "w", encoding="utf-8")

p = subprocess.Popen(
    [sys.executable, str(ROOT / "scratch/post_train_resume_guard.py")],
    cwd=str(ROOT), stdout=out, stderr=err, stdin=subprocess.DEVNULL,
    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
    close_fds=True,
)
print("GUARD_PID", p.pid)
