"""诊断：对指定引脚对，打印每条候选路径的几何冲突原因。"""
import json
import sys

sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
pairs = [("C2", "1", "R1", "1"), ("D1", "1", "R1", "1")]

pins, segs = executor._sch_obstacles(SID)
print("障碍引脚:", [f"{l}@{x},{y}" for x, y, l in pins])
print("障碍线段:", segs)

for da, pa, db, pb in pairs:
    a = executor._pin_xy(SID, da, pa)
    b = executor._pin_xy(SID, db, pb)
    print(f"\n=== {da}.{pa} {a.get('value')} -> {db}.{pb} {b.get('value')}")
    if not a.get("ok") or not b.get("ok"):
        print("  引脚查询失败", a.get("error"), b.get("error"))
        continue
    for i, cand in enumerate(executor._path_candidates(a["value"], b["value"])):
        why = executor._path_conflict(cand, pins, segs, {f"{da}.{pa}", f"{db}.{pb}"})
        print(f"  候选{i}: {json.dumps(cand)} => {why or 'OK'}")
