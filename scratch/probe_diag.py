"""定位两类问题：① 斜线段具体是哪条 ② 器件图元的真实属性键名。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from actions.layout_check import collect, _segments  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"

els = collect(SID)
print("=== 斜线段 ===")
for w in els:
    if w.get("type") != "Wire":
        continue
    for (x1, y1), (x2, y2) in _segments(w):
        if abs(x1 - x2) > 0.5 and abs(y1 - y2) > 0.5:
            print(f"net={w.get('net')} id={w.get('id')} seg=({x1},{y1})->({x2},{y2})")

print("\n=== Wire 全量 ===")
for w in els:
    if w.get("type") == "Wire":
        print(f"net={w.get('net'):8s} id={w.get('id')} line={w.get('line')}")

print("\n=== 器件原始属性 ===")
comps = executor.execute_action("get_schematic_components", {}, SID)["value"]["items"]
for c in comps[:9]:
    print(json.dumps(c, ensure_ascii=False)[:400])
