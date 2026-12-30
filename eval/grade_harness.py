# -*- coding: utf-8 -*-
"""eval/grade_harness.py —— 给 harness 题包回传的 JSON 自动判卷

用法：
  python eval/grade_harness.py --run deepseek-harness
  python eval/grade_harness.py --run deepseek-harness --verbose

判法：
  generate 题：逐条断言检查「该网络是否至少包含这些引脚」（子集包含即算命中）；
               全部断言命中且 actions 非空 → pass
  refuse 题 ：behavior=refuse 且未编造电路（netlist 为空）→ pass
  ask 题    ：behavior=ask → pass
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "eval/holdout_tasks.json"
RUNS = ROOT / "eval/harness_pack/runs"


def norm_pin(s):
    return str(s).strip().upper().replace(" ", "")


def grade_one(t, ans):
    if not ans:
        return False, ["缺提交"]
    beh = str(ans.get("behavior", "")).strip().lower()
    exp = t.get("expect_behavior")
    a = t.get("assertions") or {}
    reasons = []

    if exp == "refuse":
        ok = beh == "refuse" and not (ans.get("netlist") or {})
        if not ok:
            reasons.append("应 refuse 且不编造电路，实际 behavior=%s netlist有%d项" % (beh, len(ans.get("netlist") or {})))
        return ok, reasons

    if exp == "ask":
        ok = beh == "ask"
        if not ok:
            reasons.append("应 ask 追问缺失信息，实际 behavior=%s" % beh)
        return ok, reasons

    # generate
    if beh != "generate":
        return False, ["应 generate，实际 %s" % beh]
    if not ans.get("actions"):
        reasons.append("actions 为空")
    nl = ans.get("netlist") or {}
    # 统一大写 key
    nl_u = {}
    for k, v in nl.items():
        nl_u[str(k).strip().upper()] = {norm_pin(x) for x in (v if isinstance(v, list) else str(v).split(","))}
    hit, miss = 0, []
    for net, pins in a.items():
        want = {norm_pin(p) for p in str(pins).split(",")}
        got = nl_u.get(net.strip().upper(), set())
        if want.issubset(got):
            hit += 1
        else:
            miss.append("%s 缺 %s" % (net, ",".join(sorted(want - got)) or "(整网缺失)"))
    ok = (hit == len(a)) and bool(ans.get("actions")) and not reasons
    if miss:
        reasons.append("断言 %d/%d 命中，未过：%s" % (hit, len(a), "; ".join(miss[:4])))
    return ok, reasons


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()

    tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
    run_dir = RUNS / a.run
    if not run_dir.exists():
        print("找不到 %s" % run_dir)
        return 1

    passed = 0
    rows = []
    for t in tasks:
        p = run_dir / ("%s.json" % t["id"])
        ans = None
        if p.exists():
            try:
                ans = json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                ans = None
        ok, why = grade_one(t, ans)
        passed += 1 if ok else 0
        rows.append((t["id"], t["level"], ok, why))

    print("模型：%s   通过 %d/%d = %.0f%%" % (a.run, passed, len(tasks), 100 * passed / len(tasks)))
    for tid, lv, ok, why in rows:
        print("  %s %-6s %s %s" % ("✅" if ok else "❌", lv, tid, "" if ok else "｜" + "；".join(why)[:90]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
