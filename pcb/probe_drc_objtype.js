const pads = await eda.pcb_PrimitivePad.getAll();
const lines = await eda.pcb_PrimitiveLine.getAll();
const vias = await eda.pcb_PrimitiveVia.getAll();
const comps = await eda.pcb_PrimitiveComponent.getAll();
const tag = new Map();
for (const p of pads) tag.set(p.getState_PrimitiveId(), "pad");
for (const l of lines) tag.set(l.getState_PrimitiveId(), "line");
for (const v of vias) tag.set(v.getState_PrimitiveId(), "via");
for (const c of comps) tag.set(c.getState_PrimitiveId(), "comp");
const r = await eda.pcb_Drc.checkDetailed();
const v = (r && (r.violations || r.failedItems)) || [];
const cls = {};
const samples = {};
for (const it of v) {
  const a = tag.get(it.obj1) || (it.obj1 ? "other" : "none");
  const b = tag.get(it.obj2) || (it.obj2 ? "other" : "none");
  const k = it.errorType + ":" + a + "-" + b;
  cls[k] = (cls[k] || 0) + 1;
  if (!samples[k]) samples[k] = { x: it.position && it.position.x, y: it.position && it.position.y, need: it.clearance, minD: it.minDistance, rule: it.ruleName };
}
return { total: v.length, cls, samples, pads: pads.length, lines: lines.length, vias: vias.length };
