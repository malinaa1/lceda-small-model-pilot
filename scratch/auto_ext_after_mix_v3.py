"""守护脚本：自动补齐外部公开题评测并在 mix_v3 内部评测完成后补跑 mix_v3，最终合并联合报告。

全程不抢占训练与内部评测的 GPU：
- 若 eval_external_suite 或 eval_layered48_v3 正在运行，只 sleep 等待；
- 若总控进入 stage_c_*（准备训练/训练中）或内存不足，不启动外部评测；
- 一旦 mix_v3 adapter 已就绪、且内部 48 题评测完成（eval_layered48_mix_v3.json 含 finishedAt）或总控进入 cycle_completed：
  自动运行 eval_external_suite.py --models base,mix_v1,mix_v2,mix_v3（脚本内部会自动跳过已完成的、断点续跑未完成的），
  全齐后调用 merge_joint_report.py 生成最终报告并退出。
"""
from __future__ import annotations
import json, subprocess, sys, time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
PY = r"D:\MOD\text\.venv\Scripts\python.exe"
LOG_DIR = ROOT / "scratch/train_logs"
STATUS_FILE = ROOT / "reports/master_pipeline_v3_status.json"
EXT_DIR = ROOT / "reports/external_bench"
TAGS = ["base", "mix_v1", "mix_v2", "mix_v3"]


def is_script_running(substr):
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { "
        f"$_.CommandLine -and $_.CommandLine -like '*{substr}*' -and $_.CommandLine -notlike '*Win32_Process*' "
        "} | Select-Object -ExpandProperty ProcessId"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=20)
        for line in (r.stdout or "").splitlines():
            if line.strip().isdigit() and int(line.strip()) != os.getpid():
                return True
    except Exception:
        pass
    return False


import os


def free_mem_gb():
    import ctypes
    class MEMSTAT(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MEMSTAT()
    m.dwLength = ctypes.sizeof(MEMSTAT)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / (1024 ** 3)


def master_phase():
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8")).get("phase", "")
    except Exception:
        return ""


def ext_complete(tag):
    p = EXT_DIR / f"{tag}.json"
    if not p.exists():
        return False
    try:
        return bool(json.loads(p.read_text(encoding="utf-8")).get("complete"))
    except Exception:
        return False


def internal_v3_eval_done():
    p = ROOT / "reports/eval_layered48_mix_v3.json"
    if p.exists():
        try:
            if json.loads(p.read_text(encoding="utf-8")).get("finishedAt"):
                return True
        except Exception:
            pass
    return master_phase() in ("cycle_completed_collector_resumed", "stage_d_eval_failed")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    t_start = time.time()
    # 守护最长 8 小时
    while time.time() - t_start < 8 * 3600:
        try:
            all_done = all(ext_complete(t) for t in TAGS)
            if all_done:
                subprocess.run([PY, str(ROOT / "scratch/merge_joint_report.py")], cwd=str(ROOT), timeout=120)
                (ROOT / "reports/external_joint_done.json").write_text(
                    json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "done": True}, ensure_ascii=False), encoding="utf-8")
                print("[ext_watch] ALL external benchmarks done & joint report merged. Exit.", flush=True)
                return

            # 不要并发跑 GPU 评测
            if is_script_running("eval_external_suite.py") or is_script_running("eval_layered48_v3.py") or is_script_running("train_qwen3vl4b_qlora.py"):
                time.sleep(30)
                continue

            ph = master_phase()
            v3_adapter = (ROOT / "artifacts/lceda_4b_mix_v3/adapter_model.safetensors").exists()

            # 决定当前可跑哪些模型
            models_to_run = []
            # mix_v3 只有在内部 48 题评完、且当前不在训练阶段时才跑
            can_run_v3 = v3_adapter and internal_v3_eval_done() and not ph.startswith("stage_c_") and not ph.startswith("stage_d_")

            # base / mix_v1 / mix_v2 在外部非训练阶段可以断点续跑补齐
            non_train_phase = not ph.startswith("stage_c_") and ph != "stage_d_eval_48_3way"
            if non_train_phase and free_mem_gb() >= 3.5:
                for t in ("base", "mix_v1", "mix_v2"):
                    if not ext_complete(t):
                        models_to_run.append(t)
                if can_run_v3 and not ext_complete("mix_v3"):
                    models_to_run.append("mix_v3")

            if models_to_run:
                mstr = ",".join(models_to_run)
                print(f"[ext_watch] launching external eval for: {mstr} (phase={ph}, freeMem={free_mem_gb():.2f}GB)", flush=True)
                with open(LOG_DIR / "eval_ext_followup.out.log", "a", encoding="utf-8") as fo, \
                     open(LOG_DIR / "eval_ext_followup.err.log", "a", encoding="utf-8") as fe:
                    subprocess.run([PY, str(ROOT / "scratch/eval_external_suite.py"), "--models", mstr],
                                   cwd=str(ROOT), stdout=fo, stderr=fe, timeout=3600)
                # 跑完立刻尝试合并一次（部分模型可能还没跑齐，merge 会标注待跑）
                subprocess.run([PY, str(ROOT / "scratch/merge_joint_report.py")], cwd=str(ROOT), timeout=120)
            time.sleep(45)
        except Exception as e:
            print(f"[ext_watch] loop error: {str(e)[:120]}", flush=True)
            time.sleep(60)


if __name__ == "__main__":
    main()
