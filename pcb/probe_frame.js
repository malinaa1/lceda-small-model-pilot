// 量板框与器件的真实包围盒，判断"器件在不在框里"
const polylines = await eda.pcb_PrimitivePolyline.getAll();
const frames = [];
for (const pl of polylines) {
  if (pl.getState_Layer() !== 11) continue;
  const src = pl.getState_Polygon ? pl.getState_Polygon().getSource() : null;
  frames.push({ id: pl.getState_PrimitiveId(), src });
}
const comps = await eda.pcb_PrimitiveComponent.getAll();
let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
const rows = [];
for (const c of comps) {
  const x = c.getState_X(), y = c.getState_Y();
  rows.push({ d: c.getState_Designator(), x, y });
  x0 = Math.min(x0, x); x1 = Math.max(x1, x);
  y0 = Math.min(y0, y); y1 = Math.max(y1, y);
}
return { frames, compCount: comps.length, compCenterBBox: [x0, y0, x1, y1], sample: rows.slice(0, 4) };
