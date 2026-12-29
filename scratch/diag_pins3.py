"""验证：本会话现场摆放的器件，sch_SourcePin.getGeometry 是否正常。

用法：python scratch\\diag_pins3.py <SID>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = sys.argv[1]
ws = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))
ARGS = {
    "project_uuid": ws["project_uuid"],
    "schematic_name": ws["schematic_name"],
    "schematic_page_name": ws["schematic_page_name"],
}

print("place R99:", executor.execute_action(
    "place_symbol",
    {"lcsc": "C5879572", "x": 200, "y": 200, "designator": "R99", "rotation": 0, "requirePins": False},
    SID,
).get("ok"))

CODE = r"""
const projectId = __CLI__.args.project_uuid;
const schematicName = __CLI__.args.schematic_name;
const pageName = __CLI__.args.schematic_page_name;
const out = [];
const all = await eda.sch_PrimitiveComponent.getAll();
for (const c of all || []) {
  const des = c.getState_Designator();
  if (!des || (des !== 'R99' && des !== 'R9' && des !== 'U1')) continue;
  let geo;
  try {
    const r = await eda.sch_SourcePin.getGeometry({ projectId, schematicName, pageName, primitiveId: c.getState_PrimitiveId() });
    geo = JSON.stringify(r).slice(0, 500);
  } catch (e) { geo = 'ERR ' + String(e); }
  out.push({ des, x: c.getState_X(), y: c.getState_Y(), geo });
}
return out;
"""

res = executor.invoke(SID, CODE, ARGS, timeout_ms=90000)
for it in (res.get("value") or []):
    print(it["des"], f"({it['x']},{it['y']})", it["geo"])
