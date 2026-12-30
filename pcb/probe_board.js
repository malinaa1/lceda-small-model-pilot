const a = __CLI__.args || {};
const polys = (await eda.pcb_PrimitivePolyline.getAll()).filter((p) => p.getState_Layer() === 11);
const outline = polys.map((p) => {
  const q = p.getState_Polygon();
  return { src: q.getSource(), w: eda.pcb_MathPolygon.calculateWidth(q), h: eda.pcb_MathPolygon.calculateHeight(q) };
});
const comps = await eda.pcb_PrimitiveComponent.getAll();
const bbox = [];
for (const c of comps) {
  const pads = await c.getAllPins();
  if (!pads.length) { bbox.push({ d: c.getState_Designator(), pads: 0 }); continue; }
  let x1 = 1e9, y1 = 1e9, x2 = -1e9, y2 = -1e9;
  for (const p of pads) {
    x1 = Math.min(x1, p.getState_X()); x2 = Math.max(x2, p.getState_X());
    y1 = Math.min(y1, p.getState_Y()); y2 = Math.max(y2, p.getState_Y());
  }
  bbox.push({ d: c.getState_Designator(), x1: Math.round(x1), y1: Math.round(y1), x2: Math.round(x2), y2: Math.round(y2) });
}
const layers = {};
for (const l of await eda.pcb_PrimitiveLine.getAll()) {
  const k = l.getState_Layer();
  layers[k] = (layers[k] || 0) + 1;
}
return { outline, bbox, trackLayers: layers };
