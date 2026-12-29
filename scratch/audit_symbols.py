"""统计画布上所有非器件图元（电源/地符号、标签），定位重复叠放。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"

comps = executor.execute_action("get_schematic_components", {}, SID)["value"]["items"]
print(f"总图元 {len(comps)}")
rows = []
for c in comps:
    props = c.get("props") or {}
    des = (props.get("Designator") or "").strip()
    name = props.get("Name") or props.get("Device") or ""
    rows.append((c.get("componentType"), des, name, props.get("Value") or "", c.get("x"), c.get("y")))
for t, des, name, val, x, y in rows:
    print(f"{t:12s} des={des:6s} name={str(name)[:26]:26s} val={str(val)[:10]:10s} at=({x},{y})")

# 同坐标重复
from collections import Counter

key = Counter((str(r[0]), str(r[1]), r[4], r[5]) for r in rows)
dups = {k: v for k, v in key.items() if v > 1}
print("\n同坐标重复:", json.dumps({str(k): v for k, v in dups.items()}, ensure_ascii=False))
