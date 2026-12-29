"""检查网表里每个器件的 LCSC（Supplier Part）是否齐全，以及 get_schematic_components 的坐标。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = sys.argv[1]
raw = (executor.execute_action("read_schematic_netlist", {}, SID).get("value") or {}).get("netlist") or "{}"
data = json.loads(raw)
lcsc = {}
for comp in (data.get("components") or {}).values():
    p = comp.get("props") or {}
    lcsc[(p.get("Designator") or "").strip()] = (p.get("Supplier Part") or "").strip()
items = (executor.execute_action("get_schematic_components", {}, SID).get("value") or {}).get("items") or []
for it in items:
    des = (it.get("designator") or "").strip()
    if not des:
        print("  <no-des>", it.get("componentType"), it.get("x"), it.get("y"))
        continue
    print(f"{des:>4} lcsc={lcsc.get(des,'?'):<12} pos=({it['x']},{it['y']}) rot={it.get('rotation')} mirror={it.get('mirror')}")
