const a = __CLI__.args || {};
const place = a.place || [];
const box = a.box || null;
const res = { moved: [], missing: [] };

if (box && box.length === 4) {
  // box 的语义是 [x0, y0, x1, y1]（Python 侧按此写盘），必须自己换成 w/h。
  // 直接把它当 [x,y,w,h] 用过的后果：h 取到 0，板框退化成一条线（h=0.0394mil）。
  const [x0, y0, x1, y1] = box.map(Number);
  const w = x1 - x0;
  const h = y1 - y0;
  const existing = await eda.pcb_PrimitivePolyline.getAll();
  const oldIds = existing.filter((pl) => pl.getState_Layer() === 11).map((pl) => pl.getState_PrimitiveId());
  if (oldIds.length) await eda.pcb_PrimitivePolyline.delete(oldIds);
  const polygon = eda.pcb_MathPolygon.createPolygon(["R", x0, y0, w, h, 0, 0]);
  const pl = await eda.pcb_PrimitivePolyline.create("", 11, polygon, 5, false);
  const back = eda.pcb_MathPolygon.createPolygon(["R", x0, y0, w, h, 0, 0]);
  res.outline = { replaced: oldIds.length, id: pl.getState_PrimitiveId(), w, h, echo: back.getSource() };
}

const comps = await eda.pcb_PrimitiveComponent.getAll();
const byDes = {};
for (const c of comps) byDes[c.getState_Designator()] = c;

for (const row of place) {
  const [des, x, y, rot] = row;
  const c = byDes[des];
  if (!c) { res.missing.push(des); continue; }
  c.setState_X(Number(x));
  c.setState_Y(Number(y));
  if (rot !== undefined && rot !== null) c.setState_Rotation(Number(rot));
  await c.done();
  res.moved.push({ designator: des, x: c.getState_X(), y: c.getState_Y(), rotation: c.getState_Rotation() });
}
return res;
