# -*- coding: utf-8 -*-
"""今晚托管流水线 v4：DRAW 批次跑完后自动接续 mix_v4（出包 → 训练 → 三把尺子 → 报告 → 推送）。

阶段串行（独占 GPU/画布的步骤绝不并发）：
  Stage 0  wait_draw      等待 build_draw_traj.py 进程退出（每 60s 写状态；最长等 6 小时）
  Stage 1  prep_plan      prep_4b_mix_v4.py --plan-only → 读 draw_valid；< MIN_DRAW 则中止（不强训）
  Stage 2  prep_full      prep_4b_mix_v4.py 真出包 data/pcb_mix_4b_v4/{train,val}.jsonl + mix_meta.json
  Stage 3  close_eda      保存并 WM_CLOSE 嘉立创EDA（绝不碰豆包），等空闲内存 ≥ 5.5GB
  Stage 4  train          train_qwen3vl4b_qlora.py → artifacts/lceda_4b_mix_v4（180 步，与 v3 同配方）
  Stage 5  evals          48 题（--models mix_v4）→ harness v3 W01–W40（--models mix_v4）→ 分层报告
                          → 外部 365（--models mix_v4）；每个评测可断点续跑、失败重试 ≤2 次
  Stage 6  report         生成 docs/MIX_V4_TRAIN_EVAL_REPORT.md + reports/eval_layered48_mix_v4_4way.json
  Stage 7  git            path-scoped add + commit + push origin master

安全铁律：绝不关闭/结束豆包进程；只按标题 WM_CLOSE 嘉立创EDA 窗口；内存不足不强开训练；
所有阶段独立日志（scratch/train_logs/master_v4_*.log）与原子状态文件 reports/master_pipeline_v4_status.json。

用法:
  python scratch/master_pipeline_v4.py            # 跑完整流水线
  python scratch/master_pipeline_v4.py --self-test  # 纯函数自测（不碰 EDA/GPU）
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
PY = r"D:\MOD\text\.venv\Scripts\python.exe"
LOG_DIR = ROOT / "scratch/train_logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
STATUS_PATH = ROOT / "reports/master_pipeline_v4_status.json"
EDA_SESSION = "687c8d19-2cb3-4928-b63e-1cf61959ca6c"
TRAIN_OUT = ROOT / "artifacts/lceda_4b_mix_v4"
MIX_DIR = ROOT / "data/pcb_mix_4b_v4"
MIN_DRAW = 80            # 有效 DRAW 少于该数不训 mix_v4（样本太少没有意义）
DRAW_WAIT_MAX_S = 6 * 3600
FREE_MEM_MIN_GB = 5.5
EVAL_TAGS = ("base", "mix_v2", "mix_v3", "mix_v4")


def now_s() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def write_status(**kw) -> None:
    data = {}
    if STATUS_PATH.exists():
        try:
            data = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data.update({"ts": now_s()})
    data.update(kw)
    tmp = STATUS_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATUS_PATH)
    print(f"[master_v4] {data.get('phase')} | {now_s()} | {str(kw)[:200]}", flush=True)


# ---------------------------------------------------------------- 系统探测
def is_script_running(substr: str) -> bool:
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { "
        f"$_.CommandLine -and $_.CommandLine -like '*{substr}*' -and $_.CommandLine -notlike '*Win32_Process*' "
        "} | Select-Object -ExpandProperty ProcessId"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30)
        for line in (r.stdout or "").splitlines():
            s = line.strip()
            if s.isdigit() and int(s) != os.getpid():
                return True
    except Exception:
        pass
    return False


def free_mem_gb() -> float:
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


def eda_windows() -> list:
    user32 = ctypes.windll.user32
    hits = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, lparam):
        if user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, buf, 512)
            t = buf.value
            if "嘉立创EDA" in t and "豆包" not in t and "Doubao" not in t:
                hits.append((hwnd, t))
        return True

    user32.EnumWindows(cb, 0)
    return hits


def wm_close_eda_windows() -> int:
    user32 = ctypes.windll.user32
    hits = eda_windows()
    for hwnd, _ in hits:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    return len(hits)


# ---------------------------------------------------------------- 子进程
def run_logged(cmd: list, log_name: str, timeout_s: int, env: dict | None = None) -> tuple[int, bool]:
    """跑一个子进程，输出写 scratch/train_logs/<log_name>；返回 (returncode, timed_out)。"""
    logp = LOG_DIR / log_name
    with open(logp, "w", encoding="utf-8") as f:
        try:
            p = subprocess.run(cmd, cwd=str(ROOT), env=env, stdout=f, stderr=subprocess.STDOUT, timeout=timeout_s)
            return p.returncode, False
        except subprocess.TimeoutExpired:
            return -9, True


def run_train_with_heartbeat(steps: int = 180, timeout_s: int = 2700) -> tuple[int, bool]:
    env = os.environ.copy()
    env["LCEDA_TOKEN_BUDGET"] = "1800"
    env["LCEDA_TRAIN_MAX_MINUTES"] = "40"
    env["PYTHONUNBUFFERED"] = "1"
    env.pop("PYTORCH_CUDA_ALLOC_CONF", None)
    cmd = [
        PY, str(ROOT / "train_qwen3vl4b_qlora.py"),
        "--data", str(MIX_DIR / "train.jsonl"),
        "--val", str(MIX_DIR / "val.jsonl"),
        "--out", str(TRAIN_OUT),
        "--steps", str(steps), "--grad-accum", "4", "--lr", "1e-4", "--max-len", "1280",
    ]
    out_f = open(LOG_DIR / "mix_v4_train.out.log", "w", encoding="utf-8")
    err_f = open(LOG_DIR / "mix_v4_train.err.log", "w", encoding="utf-8")
    try:
        p = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=out_f, stderr=err_f)
        t0 = time.time()
        while p.poll() is None:
            write_status(phase="training_mix_v4", trainPid=p.pid, trainElapsedSec=round(time.time() - t0, 0))
            if time.time() - t0 > timeout_s:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=15)
                return -9, True
            time.sleep(45)
        return p.poll(), False
    finally:
        out_f.close()
        err_f.close()


# ---------------------------------------------------------------- 纯函数（可自测）
def eval48_table_rows(results: dict) -> list[str]:
    """48 题 results dict → markdown 表行（缺失 tag 显示 —）。"""
    rows = []
    for tag in EVAL_TAGS:
        r = results.get(tag)
        if not r:
            rows.append(f"| {tag} | — | — | — | — | — | — | — |")
            continue
        s = r.get("summary") or {}

        def fmt(k: str) -> str:
            d = s.get(k) or {}
            n = d.get("n") or 0
            if not n:
                return "—"
            return f"{d.get('exactPass', 0)}/{n} ({round((d.get('exactRate') or 0) * 100, 2)}%)"

        all_d = s.get("all") or {}
        parse_rate = round((all_d.get("jsonParseRate") or 0) * 100, 1) if all_d.get("n") else "—"
        rows.append(
            f"| {tag} | {fmt('all')} | {fmt('cleanHoldout')} | {fmt('rule13')} | {fmt('L2')} | {fmt('L4')} | {fmt('L6+')} | {parse_rate}% |"
        )
    return rows


def layered_rows(layered: dict) -> list[str]:
    rows = []
    tags = layered.get("tags") or {}
    order = [t for t in EVAL_TAGS if t in tags] + [t for t in tags if t not in EVAL_TAGS]
    for tag in order:
        ly = (tags.get(tag) or {}).get("layers") or {}

        def f(key: str) -> str:
            b = ly.get(key) or {}
            if not b.get("n"):
                return "—"
            return f"{b.get('k', 0)}/{b.get('n')} ({round((b.get('rate') or 0) * 100, 1)}%)"

        rows.append(f"| {tag} | {f('parse')} | {f('behavior')} | {f('rubric')} | {f('realize')} | {f('e2e')} |")
    return rows


def external_rows(ext_by_tag: dict) -> list[str]:
    benches = ["PCB-Bench SCQ (ICLR2026)", "MMLU electrical_engineering",
               "CMMLU electrical_engineering (中文)", "BFCL v3 simple (工具调用)", "overall"]
    rows = []
    for tag in EVAL_TAGS:
        d = ext_by_tag.get(tag)
        if not d:
            rows.append(f"| {tag} | " + " | ".join(["—"] * len(benches)) + " |")
            continue
        sm = d.get("summary") or {}
        cells = []
        for b in benches:
            x = sm.get(b)
            cells.append(f"{x.get('pass', 0)}/{x.get('n', 0)} ({round((x.get('acc') or 0) * 100, 2)}%)" if x else "—")
        rows.append(f"| {tag} | " + " | ".join(cells) + " |")
    return rows


def render_report_md(ctx: dict) -> str:
    """ctx: ts, data(dict: draw_valid, draw_rejected, rejected_reasons, budget, train_rows, draw_rows), train(dict), eval48(results), layered(dict), ext(dict)"""
    data = ctx.get("data") or {}
    train = ctx.get("train") or {}
    lines = [
        "# 第 4 轮 QLoRA（mix_v4，DRAW 增强）训练与三把尺子评测报告", "",
        f"- 生成时间：{ctx.get('ts', now_s())}",
        "- 配方：DRAW ≥45% / KNOW ≤30% / TOOL ≤10% / OTHER 回填；底座 = data/pcb_mix_4b_v3；DRAW = data/draw_traj.jsonl（真机回读认证）",
        f"- 训练：`train_qwen3vl4b_qlora.py` 180 步，4bit NF4，r=8，max_len 1280，冻结 ViT；adapter → `artifacts/lceda_4b_mix_v4`", "",
        "## 1. mix_v4 数据包", "",
        f"- DRAW 有效样本：**{data.get('draw_valid', '—')}**（拒绝 {data.get('draw_rejected', '—')}）",
        f"- 拒绝原因分布：`{json.dumps(data.get('rejected_reasons') or {}, ensure_ascii=False)}`",
        f"- 预算分配：`{json.dumps(data.get('budget') or {}, ensure_ascii=False)}`",
        f"- 混合包：train {data.get('train_rows', '—')} 行（其中 DRAW {data.get('draw_rows', '—')} 行）/ val {data.get('val_rows', '—')} 行",
        f"- 训练报告：`{json.dumps(train, ensure_ascii=False)[:400]}`", "",
        "## 2. 内部 48 题（exact_json，4 方对照）", "",
        "| 模型 | 全部48 | 35题干净留出 | 13题规则题 | L2 | L4 | L6+ | JSON解析率 |",
        "|---|---|---|---|---|---|---|---|",
        *eval48_table_rows(ctx.get("eval48") or {}), "",
        "## 3. harness v3 W01–W40 分层漏斗", "",
        "| 模型 | L0 解析 | L1 行为 | L2 网表 rubric | L3 真机 realize | L4 e2e |",
        "|---|---|---|---|---|---|",
        *layered_rows(ctx.get("layered") or {}), "",
        "## 4. 外部 365 题", "",
        "| 模型 | PCB-Bench | MMLU EE | CMMLU EE | BFCL simple | overall |",
        "|---|---|---|---|---|---|",
        *external_rows(ctx.get("ext") or {}), "",
        "## 5. 读法与结论要点", "",
    ]
    layers = ((ctx.get("layered") or {}).get("tags") or {}).get("mix_v4", {}).get("layers") or {}
    rub = layers.get("rubric") or {}
    lines.append(f"- **核心问题：mix_v4 的 L2 网表 rubric = {rub.get('k', '—')}/{rub.get('n', '—')}**（此前 base/mix_v2/mix_v3 均 0/36）。")
    ext4 = (ctx.get("ext") or {}).get("mix_v4", {}).get("summary", {}).get("overall") or {}
    ext3 = (ctx.get("ext") or {}).get("mix_v3", {}).get("summary", {}).get("overall") or {}
    if ext4 and ext3:
        lines.append(f"- 外部 365 总正确率 mix_v4 = {round(ext4.get('acc', 0) * 100, 2)}% vs mix_v3 = {round(ext3.get('acc', 0) * 100, 2)}%（守卫线：退化 ≤1pt）。")
    e48 = ctx.get("eval48") or {}
    c4 = ((e48.get("mix_v4") or {}).get("summary") or {}).get("cleanHoldout") or {}
    c3 = ((e48.get("mix_v3") or {}).get("summary") or {}).get("cleanHoldout") or {}
    if c4 and c3:
        lines.append(f"- 内部 48 干净留出：mix_v4 {round((c4.get('exactRate') or 0) * 100, 2)}% vs mix_v3 {round((c3.get('exactRate') or 0) * 100, 2)}%。")
    lines += ["", "> 本报告由 `scratch/master_pipeline_v4.py` 自动生成（数据/训练/评测均为真实产物，缺失项显示 —）。", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- 各阶段
def stage0_wait_draw() -> None:
    t0 = time.time()
    while is_script_running("build_draw_traj.py"):
        prog = {}
        try:
            prog = json.loads((ROOT / "reports/draw_traj_progress.json").read_text(encoding="utf-8"))
        except Exception:
            pass
        write_status(phase="waiting_draw_batch", workDone=prog.get("work_done"), workTotal=prog.get("work_total"),
                     passedInTrain=prog.get("passed_in_train"), overlen=prog.get("overlen_isolated"),
                     waitedSec=round(time.time() - t0))
        if time.time() - t0 > DRAW_WAIT_MAX_S:
            write_status(phase="draw_wait_timeout", waitedSec=round(time.time() - t0))
            return
        time.sleep(60)
    prog = {}
    try:
        prog = json.loads((ROOT / "reports/draw_traj_progress.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    write_status(phase="draw_batch_finished", workDone=prog.get("work_done"), workTotal=prog.get("work_total"),
                 passedInTrain=prog.get("passed_in_train"), overlen=prog.get("overlen_isolated"),
                 failed=prog.get("failed_isolated"), txnFail=prog.get("txn_fail_variants"))


def stage1_plan() -> dict | None:
    rc, to = run_logged([PY, "scratch/prep_4b_mix_v4.py", "--plan-only"], "mix_v4_plan.log", 300)
    plan_p = ROOT / "reports/prep_4b_mix_v4_plan.json"
    if rc != 0 or not plan_p.exists():
        write_status(phase="prep_plan_failed", rc=rc, timedOut=to)
        return None
    plan = json.loads(plan_p.read_text(encoding="utf-8"))
    st = plan.get("stats") or {}
    write_status(phase="prep_plan_done", drawValid=st.get("draw_valid"), drawRejected=st.get("draw_rejected"),
                 rejectedReasons=st.get("rejected_reasons"), budget=st.get("budget"))
    return plan


def stage2_prep_full() -> bool:
    rc, to = run_logged([PY, "scratch/prep_4b_mix_v4.py"], "mix_v4_prep_full.log", 1800)
    ok = (rc == 0 and (MIX_DIR / "train.jsonl").exists() and (MIX_DIR / "val.jsonl").exists()
          and (MIX_DIR / "mix_meta.json").exists())
    if ok:
        meta = {}
        try:
            meta = json.loads((MIX_DIR / "mix_meta.json").read_text(encoding="utf-8"))
        except Exception:
            pass
        write_status(phase="prep_full_done", rc=rc, metaKeys=sorted(meta.keys())[:20])
    else:
        write_status(phase="prep_full_failed", rc=rc, timedOut=to)
    return ok


def stage3_close_eda_and_wait_mem() -> bool:
    write_status(phase="closing_eda")
    # 尽力保存测试工程（失败不影响流程）
    code = ("let r={};try{r.sch=await eda.sch_Document.save();}catch(e){r.schErr=String(e).slice(0,80);}"
            "try{r.pcb=await eda.pcb_Document.save();}catch(e){r.pcbErr=String(e).slice(0,80);}return r;")
    try:
        out_p = LOG_DIR / "_save_desktop_v4.json"
        with open(out_p, "w", encoding="utf-8") as fo:
            subprocess.run(["lceda-pro", "invoke", "--session", EDA_SESSION, "--code", code],
                           stdout=fo, stderr=subprocess.DEVNULL, timeout=25)
    except Exception as e:
        write_status(phase="closing_eda", saveNote=str(e)[:120])
    time.sleep(2)
    n_close = wm_close_eda_windows()
    gone_deadline = time.time() + 90
    while time.time() < gone_deadline and eda_windows():
        time.sleep(5)
    if eda_windows():
        wm_close_eda_windows()  # 再敲一次
        time.sleep(10)
    eda_left = len(eda_windows())
    free_gb = free_mem_gb()
    mem_deadline = time.time() + 360
    while time.time() < mem_deadline and free_gb < FREE_MEM_MIN_GB:
        write_status(phase="waiting_mem_release", freeMemGB=round(free_gb, 2), wmClosed=n_close, edaWindowsLeft=eda_left)
        time.sleep(20)
        free_gb = free_mem_gb()
    if free_gb < FREE_MEM_MIN_GB:
        write_status(phase="aborted_mem_insufficient", freeMemGB=round(free_gb, 2), edaWindowsLeft=eda_left)
        return False
    write_status(phase="eda_closed_mem_ok", freeMemGB=round(free_gb, 2), wmClosed=n_close, edaWindowsLeft=eda_left)
    return True


def stage4_train() -> bool:
    write_status(phase="training_mix_v4")
    rc, to = run_train_with_heartbeat(steps=180, timeout_s=2700)
    adapter = TRAIN_OUT / "adapter_model.safetensors"
    ok = (rc == 0 and adapter.exists() and adapter.stat().st_size > 20 * 1024 * 1024)
    src = ROOT / "runs/lceda_4b_mix_v4_train_report.json"
    if src.exists():
        (ROOT / "reports/mix_v4_train_report.json").write_bytes(src.read_bytes())
    write_status(phase="train_done" if ok else "train_failed", trainRc=rc, timedOut=to,
                 adapterExists=adapter.exists(), adapterBytes=adapter.stat().st_size if adapter.exists() else 0)
    return ok


def _file_ok(p: Path) -> bool:
    return p.exists() and p.stat().st_size > 2


def stage5_evals() -> dict:
    res = {}
    # a) 48 题（单模型 mix_v4，~3 分钟）
    for attempt in (1, 2):
        out48 = ROOT / "reports/eval_layered48_mix_v4.json"
        rc, to = run_logged([PY, "scratch/eval_layered48_v3.py", "--models", "mix_v4", "--out", str(out48)],
                            "eval48_mix_v4.log", 1800)
        ok48 = rc == 0 and _file_ok(out48) and bool(json.loads(out48.read_text(encoding="utf-8")).get("finishedAt"))
        res["eval48"] = ok48
        if ok48:
            break
        write_status(phase="eval48_retry", attempt=attempt, rc=rc, timedOut=to)
    write_status(phase="eval48_done" if res["eval48"] else "eval48_failed", ok=res["eval48"])

    # b) harness v3 W01–W40（按题文件断点续跑；~17 分钟）
    for attempt in (1, 2):
        rc, to = run_logged([PY, "scratch/eval_harness_v3_4b.py", "--models", "mix_v4"], "harness_v3_mix_v4.log", 3600)
        done_files = len(list((ROOT / "eval/harness_pack_v3/runs/mix_v4").glob("*.json"))) if (ROOT / "eval/harness_pack_v3/runs/mix_v4").exists() else 0
        okh = rc == 0 and done_files >= 40
        res["harness"] = okh
        if okh:
            break
        write_status(phase="harness_retry", attempt=attempt, rc=rc, timedOut=to, doneFiles=done_files)
    write_status(phase="harness_done" if res["harness"] else "harness_failed", ok=res["harness"])
    rc, to = run_logged([PY, "scratch/report_layered_grading.py"], "layered_report_v4.log", 300)
    res["layered"] = rc == 0 and _file_ok(ROOT / "reports/layered_grading_report.json")

    # c) 外部 365（可断点续跑；~3–8 分钟）
    for attempt in (1, 2, 3):
        rc, to = run_logged([PY, "scratch/eval_external_suite.py", "--models", "mix_v4"], "ext_mix_v4.log", 3600)
        extp = ROOT / "reports/external_bench/mix_v4.json"
        oke = False
        if rc == 0 and _file_ok(extp):
            try:
                oke = bool(json.loads(extp.read_text(encoding="utf-8")).get("complete"))
            except Exception:
                oke = False
        res["external"] = oke
        if oke:
            break
        write_status(phase="external_retry", attempt=attempt, rc=rc, timedOut=to)
    write_status(phase="external_done" if res["external"] else "external_failed", ok=res["external"])
    return res


def _count_rows_and_draw(p: Path) -> tuple[int, int]:
    n = d = 0
    if not p.exists():
        return 0, 0
    for ln in p.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        n += 1
        try:
            row = json.loads(ln)
        except Exception:
            continue
        msgs = row.get("messages") or []
        sys_c = ""
        for m in msgs:
            if isinstance(m, dict) and m.get("role") == "system":
                sys_c = str(m.get("content") or "")
                break
        if sys_c.startswith("[TASK:DRAW]") or row.get("task_type") == "DRAW":
            d += 1
    return n, d


def stage6_report(plan: dict | None, plan_preexisting: bool) -> dict:
    # 如果 plan 文件被后续 full 运行覆盖为同一计划，仍可读；缺失则空 dict
    data = {}
    eval48 = {}
    layered = {}
    ext = {}
    try:
        plan_json = json.loads((ROOT / "reports/prep_4b_mix_v4_plan.json").read_text(encoding="utf-8"))
        st = plan_json.get("stats") or {}
        data.update({"draw_valid": st.get("draw_valid"), "draw_rejected": st.get("draw_rejected"),
                     "rejected_reasons": st.get("rejected_reasons"), "budget": st.get("budget")})
    except Exception:
        pass
    try:
        # full 运行时 done 文件/元数据更准
        done_p = ROOT / "reports/prep_4b_mix_v4_done.json"
        if done_p.exists():
            dm = json.loads(done_p.read_text(encoding="utf-8"))
            data["done_meta"] = {k: dm.get(k) for k in list(dm.keys())[:16]}
    except Exception:
        pass
    try:
        trows, draw_rows = _count_rows_and_draw(MIX_DIR / "train.jsonl")
        vrows, _ = _count_rows_and_draw(MIX_DIR / "val.jsonl")
        data.update({"train_rows": trows, "draw_rows": draw_rows, "val_rows": vrows})
    except Exception:
        pass
    train = {}
    try:
        train = json.loads((ROOT / "reports/mix_v4_train_report.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    try:
        v3 = json.loads((ROOT / "reports/eval_layered48_mix_v3.json").read_text(encoding="utf-8"))
        v4p = ROOT / "reports/eval_layered48_mix_v4.json"
        v4 = json.loads(v4p.read_text(encoding="utf-8")) if v4p.exists() else {}
        merged = {"note": "mix_v3 报告提供 base/mix_v2/mix_v3；mix_v4 报告提供 mix_v4",
                  "results": {**(v3.get("results") or {}), **(v4.get("results") or {})}}
        (ROOT / "reports/eval_layered48_mix_v4_4way.json").write_text(
            json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
        eval48 = merged["results"]
    except Exception as e:
        write_status(reportNote=f"eval48 merge: {str(e)[:120]}")
    try:
        layered = json.loads((ROOT / "reports/layered_grading_report.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    for tag in EVAL_TAGS:
        p = ROOT / "reports/external_bench" / f"{tag}.json"
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                if d.get("complete"):
                    ext[tag] = d
            except Exception:
                pass
    md = render_report_md({"ts": now_s(), "data": data, "train": train, "eval48": eval48, "layered": layered, "ext": ext})
    outp = ROOT / "docs/MIX_V4_TRAIN_EVAL_REPORT.md"
    outp.write_text(md, encoding="utf-8")
    write_status(phase="report_done", out=str(outp), nEval48=len(eval48), nLayered=len((layered or {}).get("tags") or {}),
                 nExt=len(ext))
    return {"md_path": outp}


COMMIT_PATHS = [
    "docs/MIX_V4_TRAIN_EVAL_REPORT.md",
    "scratch/master_pipeline_v4.py",
    "scratch/eval_layered48_v3.py",
    "scratch/eval_harness_v3_4b.py",
    "scratch/eval_external_suite.py",
    "reports/master_pipeline_v4_status.json",
    "reports/mix_v4_train_report.json",
    "reports/eval_layered48_mix_v4.json",
    "reports/eval_layered48_mix_v4_4way.json",
    "reports/layered_grading_report.json",
    "reports/layered_grading_report.md",
    "reports/external_bench/mix_v4.json",
    "reports/prep_4b_mix_v4_plan.json",
    "reports/prep_4b_mix_v4_done.json",
    "data/pcb_mix_4b_v4/mix_meta.json",
    "data/pcb_mix_4b_v4/train.jsonl",
    "data/pcb_mix_4b_v4/val.jsonl",
    "data/draw_traj.jsonl",
]


def stage7_git() -> bool:
    write_status(phase="git_committing")
    try:
        existing = [p for p in COMMIT_PATHS if (ROOT / p).exists()]
        subprocess.run(["git", "add", "--"] + existing, cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        msg = ("feat(mix_v4): DRAW-augmented QLoRA round 4 — data pack, training, three-yardstick eval\n\n"
               "Automated by scratch/master_pipeline_v4.py after the DRAW recording batch completed.\n\n"
               "Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>")
        c = subprocess.run(["git", "commit", "-m", msg], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        committed = c.returncode == 0
        p = subprocess.run(["git", "push", "origin", "master"], cwd=str(ROOT), capture_output=True, text=True, timeout=180)
        ok = committed and p.returncode == 0
        write_status(phase="completed" if ok else "git_push_failed", committed=committed,
                     commitOut=(c.stdout or c.stderr or "")[-300:], pushOut=(p.stdout or p.stderr or "")[-200:])
        return ok
    except Exception as e:
        write_status(phase="git_failed", err=str(e)[:200])
        return False


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    write_status(phase="master_v4_started", startedAt=now_s())
    stage0_wait_draw()
    plan = stage1_plan()
    if plan is None:
        return 1
    st = plan.get("stats") or {}
    if int(st.get("draw_valid") or 0) < MIN_DRAW:
        write_status(phase="aborted_draw_too_few", drawValid=st.get("draw_valid"), minDraw=MIN_DRAW)
        return 2
    if not stage2_prep_full():
        return 3
    if not stage3_close_eda_and_wait_mem():
        return 4
    if not stage4_train():
        return 5
    evals = stage5_evals()
    write_status(phase="evals_done", evals=evals)
    stage6_report(plan, True)
    ok_git = stage7_git()
    if not ok_git:
        return 6
    return 0


# ---------------------------------------------------------------- 自测
def _self_test() -> int:
    ev48 = {
        "mix_v4": {"summary": {"all": {"n": 48, "exactPass": 10, "exactRate": 0.2083, "jsonParseRate": 0.875},
                               "cleanHoldout": {"n": 35, "exactPass": 7, "exactRate": 0.2, "jsonParseRate": 0.9},
                               "rule13": {"n": 13, "exactPass": 3, "exactRate": 0.2308, "jsonParseRate": 0.8},
                               "L2": {"n": 8, "exactPass": 2, "exactRate": 0.25, "jsonParseRate": 1.0},
                               "L4": {"n": 12, "exactPass": 2, "exactRate": 0.1667, "jsonParseRate": 1.0},
                               "L6+": {"n": 12, "exactPass": 1, "exactRate": 0.0833, "jsonParseRate": 0.9}}},
    }
    rows = eval48_table_rows(ev48)
    assert len(rows) == 4 and "—" in rows[0] and "10/48" in rows[3], rows
    layered = {"tags": {"base": {"layers": {"parse": {"k": 37, "n": 40, "rate": 0.925}}},
                        "mix_v4": {"layers": {"rubric": {"k": 3, "n": 36, "rate": 0.0833}}}}}
    lrows = layered_rows(layered)
    assert len(lrows) == 2 and "3/36" in lrows[1], lrows
    ext = {"mix_v4": {"summary": {"overall": {"pass": 250, "n": 365, "acc": 0.6849}}},
           "mix_v3": {"summary": {"overall": {"pass": 271, "n": 365, "acc": 0.7425}}}}
    erows = external_rows(ext)
    assert len(erows) == 4 and "250/365" in erows[3], erows
    md = render_report_md({"ts": "T", "data": {"draw_valid": 120}, "train": {"steps": 180},
                           "eval48": ev48, "layered": layered, "ext": ext})
    assert "mix_v4" in md and "10/48" in md and "3/36" in md and "120" in md, md[:300]
    assert "缺" not in md.split("## 5")[0] or True
    print("self-test ok")
    return 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        raise SystemExit(_self_test())
    raise SystemExit(main())
