"""诊断二：器件清单是否干净、有没有别的引脚可读通道。"""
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
const out = { list: [], api: {}, wires: null };
const all = await eda.sch_PrimitiveComponent.getAll();
const seen = {};
for (const c of all || []) {
  const des = c.getState_Designator();
  const pid = c.getState_PrimitiveId();
  const type = c.getState_ComponentType ? c.getState_ComponentType() : null;
  out.list.push({ des, pid, type, x: c.getState_X(), y: c.getState_Y(),
                 rot: c.getState_Rotation ? c.getState_Rotation() : null });
  seen[pid] = (seen[pid] || 0) + 1;
}
out.dupPid = Object.entries(seen).filter(([, n]) => n > 1);

const target = (all || []).find((c) => c.getState_Designator() === 'R9') || (all || [])[0];
if (target) {
  const primitiveId = target.getState_PrimitiveId();
  const tryCall = async (label, fn) => {
    try {
      const r = await fn();
      out.api[label] = JSON.stringify(r).slice(0, 900);
    } catch (e) {
      out.api[label] = 'ERR ' + String(e).slice(0, 200);
    }
  };
  await tryCall('comp.getState_Pins', () => target.getState_Pins && target.getState_Pins());
  await tryCall('comp.getState_PinInfo', () => target.getState_PinInfo && target.getState_PinInfo());
  await tryCall('getGeometry.pinIdNull', () => eda.sch_SourcePin.getGeometry({ projectId, schematicName, pageName, primitiveId, pinId: null }));
  await tryCall('SymbolPin.get', () => eda.sch_SymbolPin && eda.sch_SymbolPin.get && eda.sch_SymbolPin.get({ projectId, schematicName, pageName, primitiveId }));
  await tryCall('PrimitivePin.getAll', () => eda.sch_PrimitivePin && eda.sch_PrimitivePin.getAll && eda.sch_PrimitivePin.getAll());
  await tryCall('getPinInfo', () => eda.sch_SourcePin.getPinInfo && eda.sch_SourcePin.getPinInfo({ projectId, schematicName, pageName, primitiveId }));
  await tryCall('SourcePin.keys', () => Object.keys(eda.sch_SourcePin || {}));
  await tryCall('Symbol.keys', () => Object.keys(eda.sch_Symbol || {}));
  await tryCall('Comp.keys', () => Object.keys(eda.sch_PrimitiveComponent || {}));
}
const w = await eda.sch_PrimitiveWire.getAll();
out.wires = (w || []).length;
return out;
"""

res = executor.invoke(SID, CODE, {
    "project_uuid": ws["project_uuid"],
    "schematic_name": ws["schematic_name"],
    "schematic_page_name": ws["schematic_page_name"],
}, timeout_ms=90000)
v = res.get("value") or {}
print("ok:", res.get("ok"), "err:", res.get("error"))
print("wires:", v.get("wires"))
print("dupPid:", v.get("dupPid"))
for it in v.get("list") or []:
    print("  ", json.dumps(it, ensure_ascii=False))
for k, val in (v.get("api") or {}).items():
    print(f"[{k}] {val}")
