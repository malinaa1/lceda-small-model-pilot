"""实测原理图引脚坐标，验证 connect_pins 的几何来源。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.model_eval import prepare  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"

prepare(SID, "place_r1_r2_row")
pins = executor.execute_action("get_schematic_component_pins", {}, SID)
print("ok:", pins.get("ok"))
for item in pins["value"]["items"]:
    print(f"  {item['designator']} @ ({item['x']},{item['y']})")
    for p in item["pins"]:
        print(
            f"     pin#{p['pinNumber']} name={p.get('pinName')} side={p.get('side')} "
            f"len={p.get('length')} xy=({p['x']},{p['y']})"
        )
