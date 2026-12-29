"""直探 sch_SourcePin.getGeometry，看引脚几何为什么是空的。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "89b7ac2e-f7b3-4092-9f04-1882cb3c8cda"
ws = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))

CODE = r"""
const projectId = __CLI__.args.project_uuid;
const schematicName = __CLI__.args.schematic_name;
const pageName = __CLI__.args.schematic_page_name;
const out = { projectId, schematicName, pageName, comps: [], probes: [] };
const all = await eda.sch_PrimitiveComponent.getAll();
for (const c of all || []) {
  out.comps.push({
    des: c.getState_Designator(),
    pid: c.getState_PrimitiveId(),
    x: c.getState_X(),
    y: c.getState_Y(),
    type: c.getState_ComponentType ? c.getState_ComponentType() : null,
    devUuid: c.getState_DeviceUuid ? c.getState_DeviceUuid() : null,
  });
}
const target = (all || []).find((c) => c.getState_Designator() === 'R9') || (all || [])[0];
if (target) {
  const primitiveId = target.getState_PrimitiveId();
  try {
    const r = await eda.sch_SourcePin.getGeometry({ projectId, schematicName, pageName, primitiveId });
    out.probes.push({ call: 'getGeometry', raw: JSON.stringify(r).slice(0, 1500) });
  } catch (e) {
    out.probes.push({ call: 'getGeometry', err: String(e) });
  }
  try {
    if (eda.sch_SourcePin.getAll) {
      const r2 = await eda.sch_SourcePin.getAll({ projectId, schematicName, pageName });
      out.probes.push({ call: 'SourcePin.getAll', raw: JSON.stringify(r2).slice(0, 1500) });
    }
  } catch (e) {
    out.probes.push({ call: 'SourcePin.getAll', err: String(e) });
  }
}
return out;
"""

res = executor.invoke(SID, CODE, {
    "project_uuid": ws["project_uuid"],
    "schematic_name": ws["schematic_name"],
    "schematic_page_name": ws["schematic_page_name"],
}, timeout_ms=60000)
print(json.dumps(res, ensure_ascii=False, indent=1)[:4000])
