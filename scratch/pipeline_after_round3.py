"""第三轮结束后的无人值守串行流水线（EDA 独占，单进程顺序执行，互不抢画布）：

1) probe_new_symbols.py 实测 10 个新料号引脚偏移（count_ok 不齐自动重试，最多 2 次）
2) register_probed_pins.py 写入 pin_table.py + KB pin_geometry，并跑 pin_table 自检
3) build_new_templates.py 离线生成 6 块手册新模板 + lint_templates.py 检查（新模板有 error 立即中止不画板）
4) 在真实桌面 EDA 顺序验真 8 块模板（2 块修电容坐标 + 6 块新手册模板）：
   - 每次结束截一张桌面截图存 reports/screenshots/
   - 只有 verify_<tid>.json 的 v0.passed=True 才把 verified.placeable 置 True
5) 对全部 verified.placeable=True 且非 legacy_bench 的模板启动 build_traj_v2.py 流式轨迹采集
   （每变体自带整板回读闸门，异常样本隔离到 _failed，超长隔离到 _overlen）
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
PY = sys.executable
SID = "e5d77ea3-5b96-47a3-99b1-09d025a2ea26"

LOG_DIR = ROOT / "scratch" / "pipeline_logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
(ROOT / "reports" / "screenshots").mkdir(parents=True, exist_ok=True)

STATUS_P = ROOT / "reports" / "pipeline_after_round3_status.json"
PIPE_START = time.time()

T_VERIFY = [
    "single_ldo_with_indicator",
    "cascade_ldo_5v_33_25",
    "dcdc_buck_mt2492_3v3",
    "usb_uart_ch340c_5v",
    "pmos_reverse_protection",
    "npn_lowside_driver_5v",
    "lm393_low_batt_alarm",
    "tl431_vref_2v5",
]
NEW_6 = T_VERIFY[2:]


def save_status(**kw):
    st = {}
    if STATUS_P.exists():
        try:
            st = json.loads(STATUS_P.read_text(encoding="utf-8"))
        except Exception:
            st = {}
    st.update(kw)
    st["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    st["elapsed_min"] = round((time.time() - PIPE_START) / 60, 2)
    tmp = STATUS_P.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATUS_P)


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with (LOG_DIR / "orchestrator.log").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def run_py(name: str, script_args: list[str]) -> int:
    log_p = LOG_DIR / f"{name}.log"
    log(f"START {name}: {' '.join(script_args)} (log={log_p.name})")
    with log_p.open("w", encoding="utf-8") as f:
        rc = subprocess.call([PY, "-u"] + script_args, cwd=str(ROOT), stdout=f, stderr=subprocess.STDOUT)
    log(f"DONE {name} rc={rc}")
    return rc


def screenshot(name: str):
    try:
        from PIL import ImageGrab
        p = ROOT / "reports" / "screenshots" / f"{name}_{time.strftime('%H%M%S')}.png"
        ImageGrab.grab().save(str(p))
        return str(p)
    except Exception as e:
        return f"screenshot_failed: {e}"


def main():
    start_at = 1
    if "--start-at" in sys.argv:
        start_at = int(sys.argv[sys.argv.index("--start-at") + 1])

    if start_at <= 1:
        save_status(stage="1_probe", verify_results={})
        # 1) 探测脚位（重试至多 2 次）
        ok_probe = False
        for attempt in (1, 2):
            rc = run_py(f"1_probe_try{attempt}", ["scratch/probe_new_symbols.py"])
            pp = ROOT / "data" / "probed_pin_offsets.json"
            if rc == 0 and pp.exists():
                pr = json.loads(pp.read_text(encoding="utf-8"))
                bad = [k for k, v in pr.items() if not v.get("count_ok") or v.get("err")]
                log(f"probe try{attempt}: total={len(pr)} bad={bad}")
                if len(pr) == 10 and not bad:
                    ok_probe = True
                    break
        if not ok_probe:
            save_status(stage="FAILED_probe", error="新器件脚位探测未全部成功，详见 scratch/pipeline_logs/1_probe_*.log")
            log("探测失败，流水线停止（不猜脚位、不画板）")
            return 2

        # 2) 登记脚位
        save_status(stage="2_register")
        if run_py("2_register", ["scratch/register_probed_pins.py"]) != 0:
            save_status(stage="FAILED_register")
            return 3
        if run_py("2b_pintable_selftest", ["actions/pin_table.py"]) != 0:
            save_status(stage="FAILED_pintable_selftest")
            return 4

        # 3) 生成 6 块新手册模板 + 离线 lint 闸门
        save_status(stage="3_build_and_lint")
        if run_py("3_build_new_templates", ["scratch/build_new_templates.py"]) != 0:
            save_status(stage="FAILED_build_new_templates")
            return 5
        run_py("3b_lint", ["tools/lint_templates.py"])
        lint_rows = json.loads((ROOT / "reports" / "template_lint.json").read_text(encoding="utf-8"))
        new_lint_bad = {r["template"]: [i["message"] for i in r["errors"]]
                        for r in lint_rows if r["template"] in NEW_6 and r["errors"]}
        log(f"6 新模板 lint errors: {new_lint_bad}")
        if new_lint_bad:
            save_status(stage="FAILED_new_template_lint", lint_errors=new_lint_bad)
            log("新模板未通过离线电气规则检查，停止落图（先把电路改对）")
            return 6

    # 4) 顺序 EDA 验真 8 块
    vres = {}
    save_status(stage="4_verify_templates", verify_results=vres, current_tid=None)
    for tid in T_VERIFY:
        save_status(stage="4_verify_templates", current_tid=tid, verify_results=vres)
        t_before = time.time()
        rc = run_py(f"4_verify_{tid}", ["scratch/verify_template_plan.py", SID, tid, "1"])
        vp = ROOT / "reports" / f"verify_{tid}.json"
        passed = False
        detail = {}
        if vp.exists():
            try:
                v0 = json.loads(vp.read_text(encoding="utf-8")).get("v0") or {}
                detail = v0
                # ts 格式 YYYY-MM-DDTHH:MM:SS，确保是本轮新产生的报告
                ts_epoch = time.mktime(time.strptime(v0.get("ts", "2000-01-01T00:00:00"), "%Y-%m-%dT%H:%M:%S")) if v0.get("ts") else 0
                passed = bool(v0.get("passed")) and ts_epoch >= PIPE_START - 5
            except Exception as e:
                log(f"读取 {vp.name} 异常: {e}")
        shot = screenshot(f"verify_{tid}")
        # 回写模板 verified.placeable
        tp = ROOT / "template" / "library" / f"{tid}.json"
        t = json.loads(tp.read_text(encoding="utf-8"))
        t.setdefault("verified", {})["placeable"] = bool(passed)
        t["verified"]["last_verify_ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
        t["verified"]["last_verify_passed"] = passed
        tp.write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
        vres[tid] = {
            "passed": passed, "placeable_now": bool(passed),
            "pins": detail.get("missing", []) and f"missing={len(detail.get('missing', []))}" or ("PASS" if passed else "FAIL"),
            "fails": detail.get("fails"), "seconds": detail.get("seconds"), "screenshot": shot,
        }
        save_status(stage="4_verify_templates", current_tid=tid, verify_results=vres)

    # 5) 全量流式轨迹采集（自动挑选所有 placeable=True 且非 legacy 的模板）
    save_status(stage="5_traj_v2", current_tid=None, verify_results=vres)
    run_py("5_traj_v2", ["scratch/build_traj_v2.py", "--sid", SID, "--block-steps", "5",
                         "--max-var", "3", "--out", "data/traj_v2.jsonl"])
    save_status(stage="DONE", verify_results=vres)
    log("流水线全部结束")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
