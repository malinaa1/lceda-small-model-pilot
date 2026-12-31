# -*- coding: utf-8 -*-
"""对 DeepSeek H07 判卷做归因诊断：对齐后逐网列出差异，验证"是否只是 R1↔R4 角色互换"。"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
from grade_harness_semantic import parse_nets, ref_groups

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
TASKS = json.loads((ROOT / "eval/holdout_tasks_v2.json").read_text(encoding="utf-8"))["tasks"]
t = [x for x in TASKS if x["id"].startswith("H07")][0]
ans = json.loads((ROOT / "eval/harness_pack_v2/runs/deepseek-v2/H07_breath555_typec.json").read_text(encoding="utf-8"))
pred = parse_nets(ans.get("netlist"))            # net -> set("R1.1", ...)
ref = ref_groups(t["assertions"])                # net -> set(("R1","1"), ...)

print("== 金标网 vs 预测最相近网 ==")
for net, pins in ref.items():
    rset = set("%s.%s" % x for x in pins)
    best, bs = None, -1
    for pn, pset in pred.items():
        sc = len(rset & pset)
        if sc > bs:
            best, bs = pn, sc
    miss = sorted(rset - pred.get(best, set()))
    extra = sorted(pred.get(best, set()) - rset)
    print("\n[%s] (%d脚) → 预测[%s] 交集 %d/%d" % (net, len(rset), best, bs, len(rset)))
    if miss: print("   金标有 预测缺:", miss)
    if extra: print("   预测多出:", extra)

print("\n== 预测里未与任何金标网相交的网 ==")
allref = set().union(*[set("%s.%s" % x for x in pins) for pins in ref.values()])
for pn, pset in pred.items():
    if not (pset & allref):
        print("  ", pn, sorted(pset))
