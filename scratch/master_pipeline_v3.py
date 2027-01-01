"""下一阶段全自动总控流水线（基于 mix_v2 实测结果制定的方案）。

阶段串行（独占画布/GPU 的阶段绝不并发）：
  Stage A: 解析高多层 URL 种子详情页提取 projectid + 本地标题高置信高多层候选 -> 生成高多层置顶队列 -> 优雅重启采集 worker 加载新队列
  Stage B: 高多层优先采集冲刺（6+ 层铜层板 >= 45 或满 120 分钟提前切训练；每 60s 原子写状态；worker 意外退出自动拉起最多 2 次）
  Stage C: 优雅停采集、保存桌面文档、WM_CLOSE 关嘉立创EDA（绝不碰豆包）-> 等空闲内存 >=5.5GB -> QLoRA mix_v3 训练 180 步
  Stage D: 自动跑 48 题 base / mix_v2 / mix_v3 三方对照评测，生成 Markdown 复盘报告
  Stage E: 自动恢复采集 worker 继续累积样本，总控写 cycle_completed_collector_resumed

安全铁律：
  - 绝不关闭/结束豆包进程；绝不 save 外来开源工程；绝不碰桌面 PCB2 的布线/清铜。
  - 每个大阶段独立子进程 + 独立日志文件 + 墙钟超时；内存不足不强开训练（恢复采集并退出本轮）。
"""
from __future__ import annotations
import ctypes, glob, html, json, os, re, subprocess, sys, time
from pathlib import Path

import requests

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
PY = r"D:\MOD\text\.venv\Scripts\python.exe"
LOG_DIR = ROOT / "scratch/train_logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
STATUS_PATH = ROOT / "reports/master_pipeline_v3_status.json"
STOP_FLAG = ROOT / "scratch/STOP_RELOGIN.flag"
WORKER_SCRIPT = ROOT / "scratch/relogin_dissect_worker.py"
DESKTOP_SID = "ddadad08-66b8-4fd4-baeb-df779ab0c84a"


def now_s():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def write_status(**kw):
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
    print(f"[master_v3] {data.get('phase')} | {now_s()} | {str(kw)[:180]}", flush=True)


def worker_pids():
    """仅匹配命令行含 relogin_dissect_worker.py 的 python 进程，绝不误伤其它进程。"""
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { "
        "$_.CommandLine -and $_.CommandLine -like '*relogin_dissect_worker.py*' -and $_.CommandLine -notlike '*Win32_Process*' "
        "} | Select-Object -ExpandProperty ProcessId"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=20)
        out = []
        for line in (r.stdout or "").splitlines():
            line = line.strip()
            if line.isdigit():
                pid = int(line)
                if pid != os.getpid():
                    out.append(pid)
        return out
    except Exception:
        return []


def free_mem_gb():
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


def wm_close_eda_windows():
    user32 = ctypes.windll.user32
    WM_CLOSE = 0x0010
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
    for hwnd, _ in hits:
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    return len(hits)


def safe_invoke_desktop(code, timeout_ms=20000):
    out_p = LOG_DIR / f"_save_desktop_{int(time.time())}.json"
    err_p = LOG_DIR / f"_save_desktop_{int(time.time())}.err"
    try:
        with open(out_p, "w", encoding="utf-8") as fo, open(err_p, "w", encoding="utf-8") as fe:
            p = subprocess.Popen(["lceda-pro", "invoke", "--session", DESKTOP_SID, "--code", code],
                                 stdout=fo, stderr=fe)
            deadline = time.time() + timeout_ms / 1000.0
            while time.time() < deadline and p.poll() is None:
                time.sleep(0.4)
            if p.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=10)
                return {"ok": False, "err": "timeout"}
        return json.loads(out_p.read_text(encoding="utf-8", errors="replace").strip() or "{}")
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}


def global_layer_stats():
    by_u = {}
    for p in glob.glob(str(ROOT / "data/oshwhub/fingerprints*.jsonl")):
        try:
            f = open(p, encoding="utf-8")
        except Exception:
            continue
        with f:
            for l in f:
                if not l.strip():
                    continue
                try:
                    o = json.loads(l)
                except Exception:
                    continue
                u = o.get("uuid")
                if not u:
                    continue
                if o.get("ok"):
                    by_u[u] = o
    ok_all = list(by_u.values())
    pcb_ok = [o for o in ok_all if not o.get("sch_only") and isinstance(o.get("copper_layers"), int)]
    c6 = sum(1 for o in pcb_ok if o.get("copper_layers", 0) >= 6)
    dist = {}
    for o in pcb_ok:
        k = str(o.get("copper_layers"))
        dist[k] = dist.get(k, 0) + 1
    ok_uuids = set(by_u.keys())
    return len(ok_all), len(pcb_ok), c6, dist, ok_uuids


def start_worker(log_tag):
    STOP_FLAG.unlink(missing_ok=True)
    out_f = open(LOG_DIR / f"{log_tag}.out.log", "a", encoding="utf-8")
    err_f = open(LOG_DIR / f"{log_tag}.err.log", "a", encoding="utf-8")
    p = subprocess.Popen(
        [PY, str(WORKER_SCRIPT)], cwd=str(ROOT), stdout=out_f, stderr=err_f,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS,
        close_fds=True,
    )
    time.sleep(4)
    return p.pid


def stop_worker_gracefully(timeout_s=200):
    if not worker_pids():
        return
    STOP_FLAG.write_text(now_s(), encoding="utf-8")
    deadline = time.time() + timeout_s
    while time.time() < deadline and worker_pids():
        time.sleep(4)
    for pid in worker_pids():
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=15)
    STOP_FLAG.unlink(missing_ok=True)
    time.sleep(3)


def stage_a_build_and_switch_queue():
    write_status(phase="stage_a_build_high6_queue")
    ok_uuids = global_layer_stats()[4]
    h = {"User-Agent": "Mozilla/5.0"}

    seeds = json.loads((ROOT / "data/oshwhub/high6_seed_urls.json").read_text(encoding="utf-8"))
    url_items = []
    seen_u = set()
    for url in seeds:
        if "/article/" in url or "oshwhub.com/" not in url:
            continue
        path = url.split("oshwhub.com/", 1)[1].split("?", 1)[0].strip("/")
        if path.count("/") != 1:
            continue
        try:
            r = requests.get(f"https://oshwhub.com/{path}", headers=h, timeout=15)
            tt = html.unescape(r.text)
            m_pid = re.search(r'"projectid"\s*:\s*"([0-9a-f]{32})"', tt)
            if not m_pid:
                continue
            pid = m_pid.group(1)
            mt = re.search(r"<title>(.*?)</title>", tt)
            name = (mt.group(1).replace(" - 立创开源硬件平台", "").replace(" - EDA开源硬件平台", "").strip()) if mt else path
            plain = re.sub(r"<[^>]+>", " ", tt)
            strong6 = bool(re.search(r"(打板参数|层数|采用|使用|设计)[^。；]{0,25}(6|六|8|八)\s*层", plain)) and "全部采用4层" not in plain
            if pid not in seen_u and pid not in ok_uuids:
                seen_u.add(pid)
                url_items.append({"uuid": pid, "name": name, "kind": "high6_seed_url", "strong6": strong6})
        except Exception:
            pass
        time.sleep(1.2)

    url_items.sort(key=lambda x: (not x["strong6"]))

    # 本地标题高置信 SoC/高多层词（剔除底板/扩展板/转接板/外壳降噪）
    soc_pat = re.compile(r"(RK3588|RK3576|RK3566|RK3399|ZYNQ|LPDDR4|DDR4内存|核心板.*(?:6层|8层|六层|八层)|(?:6层|8层|六层|八层).*(?:板|核心)|FPGA.*核心板)", re.I)
    neg_pat = re.compile(r"(底板|扩展板|转接板|外壳|转接卡)")
    local_items = []
    for fn in ["priority_pro_untried_queue.json", "night_pro_queue.json"]:
        fp = ROOT / "data/oshwhub" / fn
        if not fp.exists():
            continue
        try:
            arr = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        for x in arr:
            if not isinstance(x, dict):
                continue
            u, nm = x.get("uuid"), str(x.get("name") or "")
            if not u or u in ok_uuids or u in seen_u or neg_pat.search(nm):
                continue
            if soc_pat.search(nm):
                seen_u.add(u)
                local_items.append({"uuid": u, "name": nm, "kind": "high6_local_soc"})

    high6_cands = url_items + local_items
    (ROOT / "data/oshwhub/high6_candidates.json").write_text(
        json.dumps({"ts": now_s(), "count": len(high6_cands), "urlCount": len(url_items), "localCount": len(local_items), "items": high6_cands},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    # 组装新 priority_pro_untried_queue：高多层置顶，其余原有优先项与 night_pro 未 ok 项排后
    ordered, in_q = [], set()
    for it in high6_cands:
        if it["uuid"] not in in_q and it["uuid"] not in ok_uuids:
            in_q.add(it["uuid"])
            ordered.append({"uuid": it["uuid"], "name": it["name"]})
    for fn in ["priority_pro_untried_queue.json", "night_pro_queue.json"]:
        fp = ROOT / "data/oshwhub" / fn
        if not fp.exists():
            continue
        # 注意：上面循环没改文件，这里直接读原文件
        try:
            arr = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        for x in arr:
            u = x.get("uuid") if isinstance(x, dict) else None
            if u and u not in ok_uuids and u not in in_q:
                in_q.add(u)
                ordered.append({"uuid": u, "name": x.get("name") or u})

    q_path = ROOT / "data/oshwhub/priority_pro_untried_queue.json"
    q_bak = ROOT / "data/oshwhub/priority_pro_untried_queue.json.bak_v3switch"
    if not q_bak.exists() and q_path.exists():
        q_bak.write_bytes(q_path.read_bytes())
    # 原子写入避免 worker 或外部读半文件
    q_tmp = q_path.with_suffix(".json.tmp")
    q_tmp.write_text(json.dumps(ordered, ensure_ascii=False), encoding="utf-8")
    q_tmp.replace(q_path)

    stop_worker_gracefully(timeout_s=200)
    pid = start_worker("relogin_worker_v3_high6")
    write_status(phase="stage_b_collecting_high6", high6Candidates=len(high6_cands),
                 high6UrlCandidates=len(url_items), high6LocalCandidates=len(local_items),
                 newQueueTotal=len(ordered), workerPid=pid)
    return len(high6_cands)


def stage_b_collect_until_gate(max_minutes=120.0, target_c6=45):
    t0 = time.time()
    deadline = t0 + max_minutes * 60.0
    restarts = 0
    base_c6 = global_layer_stats()[2]
    while time.time() < deadline:
        _, pcb_ok, c6, dist, _ = global_layer_stats()
        wp = worker_pids()
        if not wp and restarts < 2 and time.time() < deadline - 120:
            restarts += 1
            pid = start_worker(f"relogin_worker_v3_restart{restarts}")
        else:
            pid = wp[0] if wp else None
        write_status(phase="stage_b_collecting_high6", workerPid=pid,
                     globalPcbOk=pcb_ok, count6plus=c6, c6GainSinceStart=c6 - base_c6,
                     layersDist=dist, target6plusThisRound=target_c6,
                     stageBRemainSec=round(max(0, deadline - time.time()), 0))
        if c6 >= target_c6:
            write_status(phase="stage_b_target_reached", count6plus=c6, globalPcbOk=pcb_ok)
            return "target_c6_reached"
        # 高多层候选全吃完且 worker 自然停了，也没必要空等
        if not wp and restarts >= 2:
            write_status(phase="stage_b_worker_stopped", count6plus=c6, globalPcbOk=pcb_ok)
            return "worker_stopped"
        time.sleep(60)
    return "timebox_120min_reached"


def stage_c_train_mix_v3(steps=180):
    meta_path = ROOT / "data/pcb_mix_4b_v3/mix_meta.json"
    assert meta_path.exists(), "mix_v3 meta missing"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta.get("skippedTrain") == 0 and meta.get("trainCount", 0) >= 2000, f"bad mix_v3 meta: {meta}"

    write_status(phase="stage_c_stopping_collector_for_train")
    stop_worker_gracefully(timeout_s=200)

    write_status(phase="stage_c_saving_desktop_and_closing_eda")
    sv = safe_invoke_desktop(
        "let r={pcb:null}; try { r.pcb = await eda.pcb_Document.save(); } catch(e) { r.pcb='err:'+String(e).slice(0,80); } return r;",
        timeout_ms=20000)
    time.sleep(2)
    n_close = wm_close_eda_windows()

    free_gb = free_mem_gb()
    mem_deadline = time.time() + 360
    while time.time() < mem_deadline and free_gb < 5.5:
        write_status(phase="stage_c_waiting_mem_release", freeMemGB=round(free_gb, 2), wmClosed=n_close)
        time.sleep(20)
        free_gb = free_mem_gb()

    if free_gb < 5.5:
        # 兜底：不强开训练以免 OOM，恢复采集 worker 并安全结束本轮
        pid = start_worker("relogin_worker_resume_mem_guard")
        write_status(phase="aborted_mem_insufficient_collector_resumed", freeMemGB=round(free_gb, 2), workerPid=pid)
        return False

    write_status(phase="stage_c_training_mix_v3", freeMemGBBefore=round(free_gb, 2), steps=steps)
    out_dir = ROOT / "artifacts/lceda_4b_mix_v3"
    cmd = [
        PY, str(ROOT / "train_qwen3vl4b_qlora.py"),
        "--data", str(ROOT / "data/pcb_mix_4b_v3/train.jsonl"),
        "--val", str(ROOT / "data/pcb_mix_4b_v3/val.jsonl"),
        "--out", str(out_dir),
        "--steps", str(steps), "--grad-accum", "4", "--lr", "1e-4", "--max-len", "1280",
    ]
    env = os.environ.copy()
    env["LCEDA_TOKEN_BUDGET"] = "1800"
    env["LCEDA_TRAIN_MAX_MINUTES"] = "40"
    env["PYTHONUNBUFFERED"] = "1"
    env.pop("PYTORCH_CUDA_ALLOC_CONF", None)
    out_f = open(LOG_DIR / "mix_v3_train.out.log", "w", encoding="utf-8")
    err_f = open(LOG_DIR / "mix_v3_train.err.log", "w", encoding="utf-8")
    p = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=out_f, stderr=err_f)
    t0 = time.time()
    timed_out = False
    while p.poll() is None:
        write_status(phase="stage_c_training_mix_v3", trainPid=p.pid, trainElapsedSec=round(time.time() - t0, 0))
        if time.time() - t0 > 2700:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=15)
            timed_out = True
            break
        time.sleep(45)
    rc = p.poll()
    adapter = out_dir / "adapter_model.safetensors"
    ok = (rc == 0 and adapter.exists() and adapter.stat().st_size > 20 * 1024 * 1024)
    rep_src = ROOT / "runs/lceda_4b_mix_v3_train_report.json"
    if rep_src.exists():
        (ROOT / "reports/mix_v3_train_report.json").write_bytes(rep_src.read_bytes())
    write_status(phase="stage_c_train_done" if ok else "stage_c_train_failed",
                 trainReturnCode=rc, timedOut=timed_out, adapterExists=adapter.exists(),
                 adapterBytes=adapter.stat().st_size if adapter.exists() else 0)
    return ok


def stage_d_eval_48():
    write_status(phase="stage_d_eval_48_3way")
    time.sleep(12)
    out_f = open(LOG_DIR / "eval_mix_v3.out.log", "w", encoding="utf-8")
    err_f = open(LOG_DIR / "eval_mix_v3.err.log", "w", encoding="utf-8")
    try:
        p = subprocess.run([PY, str(ROOT / "scratch/eval_layered48_v3.py")], cwd=str(ROOT),
                           stdout=out_f, stderr=err_f, timeout=1500)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        rc = -9
    rep = ROOT / "reports/eval_layered48_mix_v3.json"
    ok = (rc == 0 and rep.exists())
    write_status(phase="stage_d_eval_done" if ok else "stage_d_eval_failed", evalReturnCode=rc)
    if ok:
        try:
            r3 = json.loads(rep.read_text(encoding="utf-8"))["results"]
            lines = ["# 第 3 轮 QLoRA（mix_v3）48 题三方对照复盘报告\n",
                     f"- 完成时间：{now_s()}",
                     "- 口径：统一 `[TASK:KNOW]` 提示词、greedy `max_new_tokens=220`、exact_json 精确判分；35 题干净留出集（板 UUID 锁定未进训练）与 13 题规则题分开统计。\n",
                     "| 模型 | 全部48题通过 | 35题干净留出 | 13题规则题 | L2 | L4 | L6+ | JSON解析率 |",
                     "|---|---|---|---|---|---|---|---|"]
            label_map = {"base": "底座 base", "mix_v2": "mix_v2（第2轮）", "mix_v3": "mix_v3（本轮）"}
            for tag in ("base", "mix_v2", "mix_v3"):
                s = r3[tag]["summary"]
                def fmt(k):
                    d = s[k]
                    return f"{d['exactPass']}/{d['n']} ({round(d['exactRate']*100,2)}%)"
                lines.append(f"| {label_map[tag]} | {fmt('all')} | {fmt('cleanHoldout')} | {fmt('rule13')} | {fmt('L2')} | {fmt('L4')} | {fmt('L6+')} | {round(s['all']['jsonParseRate']*100,1)}% |")
            v3_clean = r3["mix_v3"]["summary"]["cleanHoldout"]["exactRate"]
            v2_clean = r3["mix_v2"]["summary"]["cleanHoldout"]["exactRate"]
            lines += ["\n## 结论与下一步",
                      f"- mix_v3 干净留出通过率 **{round(v3_clean*100,2)}%**，对比 mix_v2 的 **{round(v2_clean*100,2)}%** 变化 **{round((v3_clean-v2_clean)*100,2)} 个百分点**。",
                      "- 后续滚动：高多层样本（6+ 层）继续向 ≥80 块目标累积；正样本只采纳通过 DRC/未连/过孔不打焊盘门禁的真实轨迹。"]
            (ROOT / "docs/MIX_V3_TRAIN_EVAL_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        except Exception as e:
            write_status(evalReportBuildError=str(e)[:120])
    return ok


def stage_e_resume_collector():
    STOP_FLAG.unlink(missing_ok=True)
    pid = start_worker("relogin_worker_post_v3_resume")
    write_status(phase="cycle_completed_collector_resumed", workerPid=pid, finishedAt=now_s())


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    write_status(phase="master_v3_started", startedAt=now_s())
    try:
        n_cand = stage_a_build_and_switch_queue()
        reason = stage_b_collect_until_gate(max_minutes=120.0, target_c6=45)
        write_status(stageBExitReason=reason)
    except Exception as e:
        write_status(stageAOrBError=str(e)[:200])
        # 若 A/B 出错但 worker 不在跑，先兜底拉起采集
        if not worker_pids():
            start_worker("relogin_worker_err_fallback")

    ok_train = False
    try:
        ok_train = stage_c_train_mix_v3(steps=180)
    except Exception as e:
        write_status(stageCException=str(e)[:200])

    if ok_train:
        try:
            stage_d_eval_48()
        except Exception as e:
            write_status(stageDException=str(e)[:200])
    stage_e_resume_collector()


if __name__ == "__main__":
    main()
