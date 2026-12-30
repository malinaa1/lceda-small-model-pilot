# -*- coding: utf-8 -*-
"""loop/train_stub.py —— 闭环里的「训练」阶段适配器

作用：把已有的 train_lceda_v4.py 包装成闭环可调用的统一入口。
不重复实现训练逻辑，只负责：
  1) 按轮次指定 adapter 输出目录（artifacts/lceda_adapter_roundN）
  2) 传环境变量、捕获日志到 loop/logs/roundN.log
  3) 训练结束后校验 adapter 目录真的产出了文件（防「跑完没产物」）

用法：
  python loop/train_stub.py --round 2
  python loop/train_stub.py --round 2 --dry-run     # 只打印将执行的命令
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = r"D:\MOD\text\.venv\Scripts\python.exe"
TRAINER = ROOT / "train_lceda_v4.py"
LOGS = ROOT / "loop" / "logs"

# 训练期硬约束（来自项目方案）：8G 显存、max_len 1280、r=8、冻结 ViT
ENV_FIXED = {
    "LCEDA_MAX_LEN": "1280",
    "LCEDA_LORA_R": "8",
    "LCEDA_FREEZE_VIT": "1",
    "PYTHONUNBUFFERED": "1",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if not TRAINER.exists():
        print("找不到训练脚本 %s" % TRAINER)
        return 1

    adapter = ROOT / "artifacts" / ("lceda_adapter_round%d" % a.round)
    env = dict(os.environ)
    env.update(ENV_FIXED)
    env["LCEDA_ADAPTER"] = str(adapter)

    cmd = [PY, str(TRAINER)]
    print("[train_stub] adapter → %s" % adapter)
    print("[train_stub] 命令:", " ".join(cmd))
    print("[train_stub] 关键环境:", {k: v for k, v in ENV_FIXED.items()})
    if a.dry_run:
        return 0

    LOGS.mkdir(parents=True, exist_ok=True)
    log = LOGS / ("round%d.log" % a.round)
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as fp:
        p = subprocess.run(cmd, env=env, stdout=fp, stderr=subprocess.STDOUT, text=True)
    dt = time.time() - t0

    files = list(adapter.rglob("*")) if adapter.exists() else []
    n_files = len([f for f in files if f.is_file()])
    print("[train_stub] 退出码 %d，耗时 %.1f 分钟，产物 %d 个文件" % (p.returncode, dt / 60, n_files))
    print("[train_stub] 日志 %s" % log)
    if p.returncode != 0:
        print("[train_stub] 训练失败，取日志最后 20 行：")
        print("\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-20:]))
        return p.returncode
    if n_files == 0:
        print("[train_stub] 陷阱：训练正常退出但 adapter 目录为空，判为失败")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
