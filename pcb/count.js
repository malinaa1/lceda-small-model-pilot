const ls = await eda.pcb_PrimitiveLine.getAll();
const vs = await eda.pcb_PrimitiveVia.getAll();
const ps = await eda.pcb_PrimitivePour.getAll();
const pol = await eda.pcb_PrimitivePolyline.getAll();
const byLayer = {};
for (const l of ls) {
  const k = String(l.getState_Layer());
  byLayer[k] = (byLayer[k] || 0) + 1;
}
return { lines: ls.length, vias: vs.length, pours: ps.length, polylines: pol.length, byLayer };
