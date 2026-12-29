"""验收三个语义动作：connect_pins / label_pin / attach_port。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from actions import executor, schematic_verifier as sv  # noqa: E402
from eval.model_eval import prepare  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"


def nets() -> dict:
    snap = sv.snapshot_schematic(SID)
    return {(p["designator"], p["pinNumber"]): p["net"] for p in sv._netlist_pins(snap["netlist"])}


# 1) label_pin：标签压引脚
prepare(SID, "place_r1")
r = executor.execute_action("label_pin", {"designator": "R1", "pin": "1", "net_name": "VCC"}, SID)
print("label_pin ok:", r.get("ok"), json.dumps(r.get("value"), ensure_ascii=False))
print("  nets:", nets())

# 2) attach_port：引脚外侧摆电源符号并连线
prepare(SID, None)
executor.execute_action("place_symbol", {"lcsc": "C2286", "designator": "D1", "x": 700, "y": 500, "rotation": 180}, SID)
r = executor.execute_action("attach_port", {"designator": "D1", "pin": "1", "net_name": "VCC", "style": "power"}, SID)
print("attach_port ok:", r.get("ok"), json.dumps(r.get("value"), ensure_ascii=False)[:240])
print("  nets:", nets())
rep = sv.verify_schematic(SID)
print("  gates:", {f["check"]: f["status"] for f in rep["findings"]})

# 3) 完整 LED 电路：R1 —— D1，VCC 进 R1.1，GND 出 D1.2
prepare(SID, None)
executor.execute_action("place_symbol", {"lcsc": "C5879572", "designator": "R1", "x": 400, "y": 500}, SID)
executor.execute_action("place_symbol", {"lcsc": "C2286", "designator": "D1", "x": 700, "y": 500, "rotation": 180}, SID)
steps = [
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VCC", "style": "power"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "D1", "b_pin": "1", "net": "LED_NET", "label": True}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
]
for name, args in steps:
    res = executor.execute_action(name, args, SID)
    print(f"  {name}: ok={res.get('ok')} {json.dumps(res.get('value'), ensure_ascii=False)[:160]}")
print("  nets:", nets())
rep = sv.verify_schematic(SID)
print("  gates:", {f["check"]: f["status"] for f in rep["findings"]})
print("  drc detail:", json.dumps([f.get("detail") for f in rep["findings"] if f["check"] == "sch_drc_errors"], ensure_ascii=False)[:300])
