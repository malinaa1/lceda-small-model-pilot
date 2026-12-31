# -*- coding: utf-8 -*-
"""LCEDA-PILOT 通宵总控流水线（2026-12-31 夜 → 2027-01-01 08:30）。

架构：
- 主线程（独占桌面 PCB2 画布操作）：按优先级循环执行 PCB 攻关任务
    R1 基线：① Track A 官方原生铺铜直连同尺基准；② 已离线测得 failed=1 的 v3 首版真机验证；
    R2..Rn：离线 v3 rip-up 参数搜索（CPU 子进程）→ 选 Top-2 真机自写验证（每次独立子进程，finally 自动恢复最优板）
            → 滚动沉淀布线参数-结果轨迹样本到 data/overnight_sft/ → 刷新网页进度看板。
- 守护子进程（独立 lceda-pro CLI + headless 会话，与桌面 HTTP invoke 通道隔离）：
    night_dataset_worker.py 持续抓取新工程 → headless 剖解 → 每 100 块自动统计；总控监控其存活与心跳，异常退出自动重启。
- 资源与画布硬约束：
    绝不启动 GPU 训练；绝不关闭豆包 / 桌面 EDA 保护会话 / std_helper；
    到达 08:30 或检测到 scratch/STOP_OVERNIGHT.flag 时，停掉采集子进程、恢复最优画布、写总结报告后退出。
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

PY = sys.executable
LOG_DIR = ROOT / "scratch" / "overnight_logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
STOP_FLAG = ROOT / "scratch" / "STOP_OVERNIGHT.flag"
STATUS_JSON = ROOT / "reports" / "overnight_status.json"
DASH_HTML = ROOT / "reports" / "overnight_dashboard.html"
TRIALS_JSONL = ROOT / "reports" / "night_pcb_trials.jsonl"
SFT_OUT_DIR = ROOT / "data" / "overnight_sft"
SFT_OUT_DIR.mkdir(parents=True, exist_ok=True)
FINAL_DEADLINE = dt.datetime(2027, 1, 1, 8, 30, 0)
T0 = time.time()

LOG_LINES: list[str] = []
STAGE = "初始化"
DATA_PROC: subprocess.Popen | None = None
DATA_LOG_FH = None


def log(msg: str):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG_LINES.append(line)
    if len(LOG_LINES) > 120:
        del LOG_LINES[:-120]


def read_jsonl(p: Path) -> list[dict]:
    out = []
    if not p.exists():
        return out
    for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            out.append(json.loads(ln))
        except Exception:
            pass
    return out


def total_unique_ok_boards() -> int:
    u = set()
    for fp in (ROOT / "data" / "oshwhub").glob("fingerprints*.jsonl"):
        for ln in fp.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                r = json.loads(ln)
                if r.get("ok"):
                    u.add(r["uuid"])
            except Exception:
                pass
    return len(u)


def render_dashboard():
    global STAGE
    trials = read_jsonl(TRIALS_JSONL)
    night_ds = {}
    p = ROOT / "reports" / "night_dataset_status.json"
    if p.exists():
        try:
            night_ds = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    hb = {}
    hp = ROOT / "reports" / "night_dataset_heartbeat.json"
    if hp.exists():
        try:
            hb = json.loads(hp.read_text(encoding="utf-8"))
        except Exception:
            pass
    snaps = []
    sp = ROOT / "reports" / "dissect_100_snapshots.json"
    if sp.exists():
        try:
            snaps = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            pass

    self_trials = [t for t in trials if t.get("mode") == "self" and t.get("metrics")]
    best_self_unconn = min((t["metrics"].get("noConnNonGnd") if t["metrics"].get("noConnNonGnd") is not None else 999) for t in self_trials) if self_trials else -1
    total_u = total_unique_ok_boards()
    bar_pct = min(100.0, total_u / 1000.0 * 100)
    el_min = (time.time() - T0) / 60.0

    rows = []
    for t in reversed(trials[-40:]):
        m = t.get("metrics") or {}
        rb = t.get("restoredBestBoard") or {}
        restored_txt = f"ok(非G={rb.get('noConnNonGnd')},G={rb.get('noConnGnd')})" if rb else "-"
        eng = "官方原生TrackA" if t.get("mode") == "trackA_pour" else "纯自写v3(无外部补线)"
        rows.append(
            f"<tr><td>{t.get('startedAt','')[-8:]}</td><td>{t.get('tag')}</td><td>{eng}</td>"
            f"<td class='{'ok' if m.get('noConnNonGnd')==0 else 'bad'}'>{m.get('noConnNonGnd')}</td>"
            f"<td>{m.get('noConnGnd')}</td><td>{m.get('spacingCount')}</td><td>{m.get('inPadCount')}</td>"
            f"<td>{m.get('segCount')}/{m.get('viaCount')}</td><td>{round((m.get('totalLenMil') or 0),0)}</td>"
            f"<td>{m.get('angle45Ratio')}</td><td class='mut'>{restored_txt}</td><td class='mut'>{Path(m.get('screenshot','')).name}</td></tr>"
        )
    srows = []
    for s in snaps[-10:]:
        srows.append(f"<tr><td>#{s['batchIndex']}</td><td>{s['time']}</td><td>{s['count']}</td><td>{s['medianTracks']}</td><td>{s['medianVias']}</td><td>{s['medianSchComponents']}</td><td>{s['withNetlistPct']}%</td><td>{s['layerDist']}</td></tr>")

    log_html = "".join(f"<div>{ln.replace('<','&lt;')}</div>" for ln in LOG_LINES[-22:])
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    html = f"""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="15"><title>LCEDA-PILOT 通宵总控实时看板</title>
<style>
body{{margin:0;background:#0e1116;color:#dfe6f0;font:13px/1.55 "Segoe UI","Microsoft YaHei",sans-serif}}
.wrap{{max-width:1440px;margin:0 auto;padding:22px}}
h1{{font-size:20px;margin:0 0 4px}} h2{{font-size:15px;margin:22px 0 8px;color:#8fb8ff}}
.cards{{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin:14px 0}}
.card{{background:#161b24;border:1px solid #232a36;border-radius:10px;padding:12px 14px}}
.k{{color:#7d8797;font-size:12px}} .v{{font-size:22px;font-weight:700;margin-top:3px}}
.bar{{height:10px;background:#1c2230;border-radius:6px;overflow:hidden;margin:4px 0 14px}}
.bar i{{display:block;height:100%;background:linear-gradient(90deg,#2f81f7,#39d353)}}
table{{width:100%;border-collapse:collapse;font-size:12px;background:#11151c;border-radius:8px;overflow:hidden}}
th,td{{padding:6px 8px;border-bottom:1px solid #1f2632;text-align:left}}
th{{color:#8b98ab;font-weight:600;background:#161b24}}
.ok{{color:#39d353;font-weight:700}} .bad{{color:#f85149;font-weight:700}} .mut{{color:#8b98ab;font-size:11px}}
.logbox{{background:#11151c;border:1px solid #232a36;border-radius:8px;padding:10px;font-family:Consolas,monospace;font-size:12px;max-height:320px;overflow:auto}}
</style></head><body><div class="wrap">
<h1>LCEDA-PILOT 通宵无人值守总控 · 实时进度看板</h1>
<div class="mut">方案文档 docs/OVERNIGHT_PLAN_20261231.md ｜ 15 秒自动刷新 ｜ 最近更新 {now} ｜ 预计运行至 2027-01-01 08:30</div>
<div class="cards">
<div class="card"><div class="k">主线程当前阶段</div><div class="v" style="font-size:15px">{STAGE}</div><div class="mut">已运行 {int(el_min)} 分钟</div></div>
<div class="card"><div class="k">纯自写真机最佳非GND未连</div><div class="v">{best_self_unconn}</div><div class="mut">目标 0（不靠原生补线）</div></div>
<div class="card"><div class="k">已剖解唯一成功工程数（目标1000+）</div><div class="v">{total_u}</div><div class="bar"><i style="width:{bar_pct:.1f}%"></i></div><div class="mut">夜间新文件成功 {night_ds.get('nightOk',0)} 块</div></div>
<div class="card"><div class="k">专业版待剖余量 / 权限待补</div><div class="v">{night_ds.get('proQueueRemaining','-')} / {night_ds.get('failedQueueLen','-')}</div><div class="mut">采集心跳: {hb.get('stage','-')} {hb.get('ts','')[-8:]}</div></div>
<div class="card"><div class="k">PCB 真机实验次数</div><div class="v">{len(trials)}</div><div class="mut">其中纯自写 {len(self_trials)} 次</div></div>
<div class="card"><div class="k">画布安全承诺</div><div class="v ok" style="font-size:15px">每轮自动恢复最优成品板</div><div class="mut">每次实验后恢复并 checkDetailed 验证</div></div>
</div>
<h2>一、PCB 真机布线实验明细（自写 v3 与官方 Track A 分开口径）</h2>
<table><thead><tr><th>时间</th><th>Tag</th><th>口径</th><th>非GND未连</th><th>GND未连</th><th>违规</th><th>盘中孔</th><th>段/孔</th><th>总长mil</th><th>45°比</th><th>实验后恢复基线</th><th>截图</th></tr></thead>
<tbody>{''.join(rows) if rows else '<tr><td colspan="12" class="mut">首轮实验进行中...</td></tr>'}</tbody></table>
<h2>二、开源工程剖解·每 100 块自动统计快照</h2>
<table><thead><tr><th>夜批</th><th>时间</th><th>样本数</th><th>走线中位</th><th>过孔中位</th><th>网表元件中位</th><th>含网表率</th><th>铜层分布</th></tr></thead>
<tbody>{''.join(srows) if srows else '<tr><td colspan="8" class="mut">未满 100 块新样本时暂无批次快照（累计满 100 自动写入）</td></tr>'}</tbody></table>
<h2>三、总控最近日志</h2>
<div class="logbox">{log_html}</div>
</div></body></html>"""
    tmp = DASH_HTML.with_suffix(".html.tmp")
    tmp.write_text(html, encoding="utf-8")
    tmp.replace(DASH_HTML)

    st = {
        "ts": now, "stage": STAGE, "elapsedMin": round(el_min, 1), "deadline": FINAL_DEADLINE.strftime("%Y-%m-%d %H:%M:%S"),
        "trialsCount": len(trials), "selfTrialsCount": len(self_trials), "bestSelfNonGndUnconn": best_self_unconn,
        "totalUniqueOkBoards": total_u, "nightDataset": night_ds,
    }
    STATUS_JSON.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def ensure_dataset_worker():
    global DATA_PROC, DATA_LOG_FH
    if STOP_FLAG.exists():
        return
    if DATA_PROC is not None and DATA_PROC.poll() is None:
        # 活着，检查心跳是否超时（>15分钟无心跳视为卡死，重启）
        hp = ROOT / "reports" / "night_dataset_heartbeat.json"
        if hp.exists():
            try:
                h = json.loads(hp.read_text(encoding="utf-8"))
                if time.time() - float(h.get("epoch", time.time())) > 900:
                    log("数据采集 worker 心跳超时 >900s，重启 worker 子进程")
                    DATA_PROC.terminate()
                    time.sleep(3)
            except Exception:
                pass
        if DATA_PROC.poll() is None:
            return
    # 拉起新 worker（独立进程组）
    logf = open(LOG_DIR / "dataset_worker.log", "a", encoding="utf-8")
    DATA_LOG_FH = logf
    DATA_PROC = subprocess.Popen(
        [PY, str(ROOT / "scratch" / "night_dataset_worker.py")],
        cwd=str(ROOT), stdout=logf, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    log(f"启动数据采集剖解子进程 PID={DATA_PROC.pid}")


def run_subproc(args: list[str], timeout_s: int, log_name: str) -> dict:
    logf = open(LOG_DIR / log_name, "a", encoding="utf-8")
    t0 = time.time()
    try:
        p = subprocess.run([PY] + args, cwd=str(ROOT), stdout=logf, stderr=subprocess.STDOUT, timeout=timeout_s)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        rc = -999
        log(f"子进程超时({timeout_s}s)被终止: {' '.join(args[:3])}（其内部 finally 恢复可能未完成，总控将兜底恢复画布）")
    finally:
        logf.close()
    return {"rc": rc, "sec": round(time.time() - t0, 1)}


def check_canvas_and_recover_if_needed(tag: str):
    """确认画布处于最优基线；若上次实验超时把画布留在实验态，强制恢复最优板。"""
    try:
        import night_board_ops as nb
        m = nb.evaluate(f"master_verify_{tag}", save=False)
        if m.get("noConnNonGnd") != 0 or m.get("noConnGnd") != 0:
            log(f"检测到画布偏离最优基线(非GND={m.get('noConnNonGnd')},GND={m.get('noConnGnd')})，执行恢复")
            nb.restore_best_board(f"master_recover_{tag}")
    except Exception as e:
        log(f"画布自检异常: {str(e)[:120]}，执行兜底恢复")
        try:
            import night_board_ops as nb
            nb.restore_best_board(f"master_recover2_{tag}")
        except Exception as e2:
            log(f"兜底恢复异常: {str(e2)[:120]}")


def append_sft_samples(round_num: int, trials_new: list[dict], offline_best: dict):
    """滚动生成布线策略轨迹样本（状态→参数决策，附可验证指标结果）。"""
    out = SFT_OUT_DIR / "pcb_routing_strategy_overnight.jsonl"
    with open(out, "a", encoding="utf-8") as f:
        for t in trials_new:
            m = t.get("metrics") or {}
            if not m:
                continue
            user = (f"PCB双面板布线规划任务：板框3030x920mil，规则铜净距23.56mil、过孔外径24mil/孔12mil，"
                    f"要求信号45°出线、过孔不压SMD焊盘、GND采用正反面板框同大实心直连铺铜。"
                    f"给定布线策略参数 {json.dumps(t.get('meta', {}), ensure_ascii=False)[:320]}，输出布线策略方案JSON。")
            assistant = json.dumps({
                "router": t.get("engine"), "allowExternalAutoroute": bool(t.get("externalAutorouteUsed")),
                "pour": {"net": "GND", "layers": [1, 2], "connectionMethod": "Direct-connected", "region": "board_outline"},
                "verify": ["checkDetailed", "inPadViaScan", "screenshotReview"],
            }, ensure_ascii=False)
            f.write(json.dumps({"messages": [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}],
                                "meta": {"tag": t.get("tag"), "metrics": m}}, ensure_ascii=False) + "\n")


def main():
    global STAGE
    log("通宵总控启动，目标截止时间 " + FINAL_DEADLINE.strftime("%Y-%m-%d %H:%M:%S"))
    (ROOT / "runs" / "overnight_master.pid").write_text(str(__import__("os").getpid()), encoding="utf-8")
    ensure_dataset_worker()
    render_dashboard()

    rnd = 1
    prev_trial_keys = set()
    try:
        # 先做一次当前画布只读基线确认
        STAGE = "R1：确认当前画布基线"
        render_dashboard()
        try:
            import night_board_ops as nb
            base = nb.evaluate("overnight_start_baseline", save=False)
            log(f"起始画布基线：非GND={base.get('noConnNonGnd')} GND={base.get('noConnGnd')} 违规={base.get('spacingCount')} 盘中孔={base.get('inPadCount')}")
        except Exception as e:
            log(f"基线检查异常 {e}，继续")

        # R1a: Track A 官方原生铺铜直连同尺基准
        STAGE = "R1a：Track A 官方原生布线 + GND直连铺铜基准"
        render_dashboard()
        r_ta = run_subproc(["scratch/night_trial_runner.py", "--mode", "trackA_pour", "--tag", "trackA_pour_baseline_r1"],
                           timeout_s=600, log_name="trial_trackA_r1.log")
        log(f"Track A 铺铜基准完成 rc={r_ta['rc']} 耗时={r_ta['sec']}s")
        check_canvas_and_recover_if_needed("after_trackA")

        # R1b: 离线已验证 failed=1 的 v3 首版真机直测
        first_cand = ROOT / "runs" / "night_v3_candidate_v3_base_vbat1.json"
        if first_cand.exists():
            STAGE = "R1b：v3 自写首版（离线failed=1）真机验证"
            render_dashboard()
            r_s1 = run_subproc(["scratch/night_trial_runner.py", "--mode", "self", "--routes", str(first_cand),
                                "--tag", "self_v3_first_offline1", "--meta",
                                json.dumps({"kw": {"tier_map": {"VBAT": 1, "CHRG": 1, "VBUS": 3}}, "offlineFailed": 1, "engine": "pure_self_route_v3_ripup"}, ensure_ascii=False)],
                               timeout_s=420, log_name="trial_self_r1b.log")
            log(f"v3 首版真机验证完成 rc={r_s1['rc']} 耗时={r_s1['sec']}s")

        # 主循环
        rnd = 2
        while not STOP_FLAG.exists():
            if dt.datetime.now() >= FINAL_DEADLINE:
                log("已到 08:30 截止时间，正常收尾退出")
                break
            ensure_dataset_worker()
            render_dashboard()

            # 1. 离线 v3 参数搜索（纯 CPU）
            STAGE = f"R{rnd}：离线 v3 拆线重布参数搜索（CPU）"
            render_dashboard()
            r_off = run_subproc(["scratch/night_offline_search.py", "--round", str(rnd), "--count", "10"],
                                timeout_s=680, log_name=f"offline_r{rnd}.log")
            best_p = ROOT / f"reports/night_offline_best_r{rnd}.json"
            best_info = json.loads(best_p.read_text(encoding="utf-8")) if best_p.exists() else {}
            log(f"R{rnd} 离线搜索完成 rc={r_off['rc']} 离线最佳未连边={best_info.get('bestFailed')}")

            # 2. 挑 Top 候选做真机纯自写验证（每次独立子进程，内部自动恢复画布）
            cands = (best_info.get("best") or [])[:2]
            # 避免同一离线 failed=5 以上的劣质候选反复真机跑：优先离线 failed <= 3 的，若都没有则只真机跑第 1 名
            chosen = [c for c in cands if (c.get("stats", {}).get("failedCount", 999) <= 3)] or cands[:1]
            for ci, c in enumerate(chosen):
                if STOP_FLAG.exists() or dt.datetime.now() >= FINAL_DEADLINE:
                    break
                rf = c.get("routesFile")
                if not rf or not Path(rf).exists():
                    continue
                STAGE = f"R{rnd}：纯自写候选 #{ci+1}（离线未连={c.get('stats',{}).get('failedCount')}）真机验证"
                render_dashboard()
                meta = json.dumps({"kw": c.get("kw"), "offlineFailed": c.get("stats", {}).get("failedCount"),
                                   "engine": "pure_self_route_v3_ripup"}, ensure_ascii=False)
                r_t = run_subproc(["scratch/night_trial_runner.py", "--mode", "self", "--routes", rf,
                                   "--tag", f"self_r{rnd}_c{ci}", "--meta", meta],
                                  timeout_s=420, log_name=f"trial_r{rnd}_c{ci}.log")
                log(f"R{rnd} 自写候选#{ci+1} 真机完成 rc={r_t['rc']} 耗时={r_t['sec']}s")

            # 若子进程超时导致画布偏离最优，强制恢复并验证
            check_canvas_and_recover_if_needed(f"after_r{rnd}")

            # 3. 滚动沉淀 SFT 轨迹样本并刷新看板
            trials_now = read_jsonl(TRIALS_JSONL)
            new_trials = [t for t in trials_now if f"{t.get('tag')}" not in prev_trial_keys]
            prev_trial_keys.update(t.get("tag") for t in trials_now)
            append_sft_samples(rnd, new_trials, best_info)
            render_dashboard()
            log(f"R{rnd} 全部收尾完成，当前累计去重成功剖解 {total_unique_ok_boards()} 块，休息 15s 进入下一轮")
            for _ in range(15):
                if STOP_FLAG.exists():
                    break
                time.sleep(1)
            rnd += 1
    except Exception as e:
        import traceback
        log(f"主控主循环捕获异常: {e}\n{traceback.format_exc()[-600:]}")
    finally:
        STAGE = "收尾恢复最优画布中"
        render_dashboard()
        log("执行收尾：停止采集子进程，恢复并保存最优画布")
        if DATA_PROC is not None and DATA_PROC.poll() is None:
            try:
                DATA_PROC.terminate()
                DATA_PROC.wait(timeout=15)
            except Exception:
                pass
        try:
            import night_board_ops as nb
            fin = nb.restore_best_board("overnight_final_best_board")
            log(f"最终画布恢复结果：非GND={fin.get('noConnNonGnd')} GND={fin.get('noConnGnd')} 截图={fin.get('screenshot')}")
        except Exception as e:
            log(f"最终恢复异常: {e}")
        summary = {
            "finishedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "elapsedMin": round((time.time() - T0) / 60, 1),
            "trials": read_jsonl(TRIALS_JSONL),
            "totalUniqueOkBoards": total_unique_ok_boards(),
            "nightDatasetStatus": json.loads((ROOT / "reports" / "night_dataset_status.json").read_text(encoding="utf-8")) if (ROOT / "reports" / "night_dataset_status.json").exists() else {},
        }
        (ROOT / "reports" / "overnight_final_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        STAGE = "已结束（最优画布已恢复保存）"
        render_dashboard()
        log("通宵总控已退出")


if __name__ == "__main__":
    main()
