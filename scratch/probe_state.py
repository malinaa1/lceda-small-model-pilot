"""只读探针：确认当前 EDA 会话里器件与引脚还能不能读到。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "919af797-259b-4d5a-94b2-218b6ebdb446"

print("open:", executor.execute_action("open_schematic", {}, SID).get("ok"))
comps = (executor.execute_action("get_schematic_components", {}, SID).get("value") or {}).get("items") or []
print("components:", len(comps))
print("designators:", [c.get("designator") or (c.get("props") or {}).get("Designator") for c in comps])
raw = executor.execute_action("get_schematic_component_pins", {"designator": "U1"}, SID)
print("U1 pins raw:", json.dumps(raw, ensure_ascii=False)[:600])
print("_pin_xy U1.9:", executor._pin_xy(SID, "U1", "9"))
