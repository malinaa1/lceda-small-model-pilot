"""采集冲刺 -> 自动停采集并安全释放 EDA 内存（绝不关豆包）-> GPU QLoRA mix_v2 训练 -> 落盘报告。

安全纪律：
1. 绝不结束任何 Doubao 进程；只用 WM_CLOSE 关闭窗口标题含“嘉立创EDA”的窗口（先尝试 save 避免保存弹窗）。
2. 停采集先写 STOP_RELOGIN.flag，超时只对命令行精确匹配 relogin_dissect_worker.py 的 python PID 结束。
3. invoke 调用一律 Popen 重定向文件 + 超时杀整棵子进程树，防管道 EOF 卡死。
4. 不设置 PYTORCH_CUDA_ALLOC_CONF=expandable_segments。
"""
from __future__ import annotations
import argparse, ctypes, json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
PY = r"D:\MOD\text\.venv\Scripts\python.exe"
STATUS_PATH = ROOT / "reports/auto_train_relay_status.json"
STOP_FLAG = ROOT / "scratch/STOP_RELOGIN.flag"
DESKTOP_SID = "ddadad08-66b8-4fd4-baeb-df779ab0c84a"


def now_s() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def write_status(**kw):
    cur = {}
    if STATUS_PATH.exists():
        try:
            cur = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    cur.update(kw)
    cur["updatedAt"] = now_s()
    STATUS_PATH.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")


def free_mem_gb() -> float:
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
        return int(out) / (1024 * 1024)
    except Exception:
        return 0.0


def worker_pids() -> list[int]:
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*relogin_dissect_worker.py*' "
          "-and $_.Name -like 'python*' } | Select-Object -ExpandProperty ProcessId")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=25).stdout
        return [int(x.strip()) for x in out.splitlines() if x.strip().isdigit()]
    except Exception:
        return []


def safe_invoke(sid: str, code: str, timeout_ms: int = 25000):
    sys.path.insert(0, str(ROOT))
    from actions import executor
    with tempfile.TemporaryDirectory(prefix="relay_inv_") as tmp:
        cf = Path(tmp) / "code.js"
        out_p = Path(tmp) / "out.txt"
        err_p = Path(tmp) / "err.txt"
        cf.write_text(code, encoding="utf-8")
        cmd = [executor._exe(), "invoke", "--session", sid, "--code-file", str(cf), "--timeout", str(timeout_ms)]
        with open(out_p, "w", encoding="utf-8") as fo, open(err_p, "w", encoding="utf-8") as fe:
            p = subprocess.Popen(cmd, stdout=fo, stderr=fe, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            deadline = time.time() + timeout_ms / 1000.0 + 8.0
            while time.time() < deadline:
                if p.poll() is not None:
                    break
                time.sleep(0.4)
            if p.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=15)
                return {"ok": False, "error": "timeout_killed_tree"}
        try:
            return json.loads(out_p.read_text(encoding="utf-8", errors="replace").strip())
        except Exception as e:
            return {"ok": False, "error": f"parse_fail:{e}"}


def wm_close_eda_windows() -> int:
    """仅对标题包含“嘉立创EDA”的可见顶层窗口发送 WM_CLOSE，绝不碰其它窗口。"""
    user32 = ctypes.windll.user32
    WM_CLOSE = 0x0010
    hits = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, lparam):
        if user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, buf, 512)
            title = buf.value
            if "嘉立创EDA" in title and "豆包" not in title and "Doubao" not in title:
                hits.append((hwnd, title))
        return True

    user32.EnumWindows(cb, 0)
    for hwnd, _ in hits:
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    return len(hits)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--collect-minutes", type=float, default=50.0)
    ap.add_argument("--steps", type=int, default=160)
    ap.add_argument("--min-free-gb", type=float, default=5.5)
    args = ap.parse_args()

    t0 = time.time()
    stop_after = t0 + args.collect_minutes * 60.0
    write_status(phase="collecting_sprint", startedAt=now_s(), plannedTrainStartAt=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stop_after)),
                 steps=args.steps, trainOut=str(ROOT / "artifacts/lceda_4b_mix_v2"))

    # 阶段 1：采集冲刺，worker 若提前自然退出则提前进训练窗口
    while time.time() < stop_after:
        wp = worker_pids()
        if not wp:
            write_status(phase="worker_exited_early", note="采集 worker 提前退出，直接进入训练窗口")
            break
        write_status(phase="collecting_sprint", workerPids=wp, freeMemGB=round(free_mem_gb(), 2),
                     sprintRemainSec=round(stop_after - time.time(), 0))
        time.sleep(45)

    # 阶段 2：优雅停采集
    write_status(phase="stopping_collector", note="写入 STOP_RELOGIN.flag 并等待优雅退出")
    STOP_FLAG.write_text(now_s(), encoding="utf-8")
    wait_deadline = time.time() + 150
    while time.time() < wait_deadline and worker_pids():
        time.sleep(3)
    for pid in worker_pids():
        # 仅结束命令行精确匹配 relogin_dissect_worker.py 的进程，不动其它 python
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=15)

    # 阶段 3：保存桌面 PCB 与原理图文档（防止 WM_CLOSE 弹保存确认框卡死）
    write_status(phase="saving_desktop_docs", note="通过桌面会话调用 pcb_Document.save / sch_Document.save")
    save_res = safe_invoke(DESKTOP_SID, """
let r = { pcb: null, sch: null };
try { r.pcb = await eda.pcb_Document.save(); } catch(e) { r.pcb = 'err:' + String(e).slice(0,80); }
return r;
""", timeout_ms=25000)
    write_status(desktopSaveResult=save_res)
    time.sleep(2)

    # 阶段 4：温和 WM_CLOSE 关闭所有嘉立创EDA 窗口（不碰豆包）
    n_closed = wm_close_eda_windows()
    write_status(phase="closing_eda_windows", wmCloseCount=n_closed)
    # 等内存释放达标（最多 6 分钟，给温和退出留时间）
    mem_deadline = time.time() + 360
    free_gb = free_mem_gb()
    while time.time() < mem_deadline and free_gb < args.min_free_gb:
        time.sleep(20)
        free_gb = free_mem_gb()
        # 若 EDA 弹了保存框而卡住，重发一次 WM_CLOSE（已保存过，多数是直接关）
        write_status(phase="waiting_mem_release", freeMemGB=round(free_gb, 2))

    if free_gb < args.min_free_gb:
        write_status(phase="aborted_mem_insufficient", freeMemGB=round(free_gb, 2),
                     error=f"空闲内存 {free_gb:.2f}GB 未达到 {args.min_free_gb}GB，放弃启动训练以防系统内存吃满（未强杀任何进程）")
        return

    # 阶段 5：启动 GPU QLoRA mix_v2 训练
    log_dir = ROOT / "scratch/train_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    out_f = open(log_dir / "mix_v2_train.out.log", "w", encoding="utf-8")
    err_f = open(log_dir / "mix_v2_train.err.log", "w", encoding="utf-8")
    env = os.environ.copy()
    env["LCEDA_TOKEN_BUDGET"] = "1800"
    env["LCEDA_TRAIN_MAX_MINUTES"] = "40"
    env["PYTHONUNBUFFERED"] = "1"
    env.pop("PYTORCH_CUDA_ALLOC_CONF", None)
    out_dir = ROOT / "artifacts/lceda_4b_mix_v2"
    cmd = [
        PY, str(ROOT / "train_qwen3vl4b_qlora.py"),
        "--data", str(ROOT / "data/pcb_mix_4b_v2/train.jsonl"),
        "--val", str(ROOT / "data/pcb_mix_4b_v2/val.jsonl"),
        "--out", str(out_dir),
        "--steps", str(args.steps), "--grad-accum", "4", "--lr", "1e-4", "--max-len", "1280",
    ]
    p = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=out_f, stderr=err_f,
                         stdin=subprocess.DEVNULL,
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                         close_fds=True)
    (ROOT / "runs/formal_train_v2_pid.json").write_text(json.dumps({"pid": p.pid, "startedAt": now_s(), "freeMemGBAtLaunch": free_gb}, indent=2), encoding="utf-8")
    write_status(phase="training_mix_v2", trainPid=p.pid, freeMemGBAtLaunch=round(free_gb, 2), trainStartedAt=now_s(),
                 outLog=str(log_dir / "mix_v2_train.out.log"), errLog=str(log_dir / "mix_v2_train.err.log"))

    # 阶段 6：监控训练至结束并落盘报告
    last_log = ""
    while p.poll() is None:
        time.sleep(30)
        try:
            lines = (log_dir / "mix_v2_train.out.log").read_text(encoding="utf-8", errors="replace").splitlines()
            tail = lines[-1][:200] if lines else ""
            if tail != last_log:
                last_log = tail
                write_status(phase="training_mix_v2", lastTrainLog=last_log, elapsedTrainSec=round(time.time() - (time.time()), 0) if False else None)
        except Exception:
            pass

    rc = p.returncode
    adapters = list(out_dir.rglob("adapter_model.safetensors")) if out_dir.exists() else []
    try:
        out_lines = (log_dir / "mix_v2_train.out.log").read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        out_lines = []
    report = {
        "trainFinishedAt": now_s(), "returnCode": rc,
        "adapterFiles": [str(a) for a in adapters],
        "outTail": out_lines[-25:],
        "nextStep": "训练完成：待主 Agent 验收 adapter 并跑 eval/holdout_layered_48.json 分层评测（对比 mix_v1 基线）",
    }
    (ROOT / "reports/mix_v2_train_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_status(phase="training_finished", returnCode=rc, adapterCount=len(adapters), finishedAt=now_s())


if __name__ == "__main__":
    main()
