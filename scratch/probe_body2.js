const out = { parents: {}, counts: {} };
function bb(pts) {
  let x1 = 1e9, y1 = 1e9, x2 = -1e9, y2 = -1e9;
  for (const p of pts) {
    x1 = Math.min(x1, p[0]); x2 = Math.max(x2, p[0]);
    y1 = Math.min(y1, p[1]); y2 = Math.max(y2, p[1]);
  }
  return [x1, y1, x2, y2];
}
function add(parent, box) {
  if (!parent || !box) return;
  const cur = out.parents[parent];
  if (!cur) { out.parents[parent] = box; return; }
  out.parents[parent] = [Math.min(cur[0], box[0]), Math.min(cur[1], box[1]),
                         Math.max(cur[2], box[2]), Math.max(cur[3], box[3])];
}
const polys = await eda.pcb_PrimitivePolyline.getAll();
out.counts.poly = polys.length;
for (const p of polys) {
  let pid = null;
  try { pid = p.getState_ParentComponentPrimitiveId(); } catch (e) { pid = null; }
  if (!pid) continue;
  let pts = null;
  try {
    const src = p.getState_Polygon().getSource();
    if (Array.isArray(src) && src[0] === "R") {
      const [, x, y, w, h] = src;
      pts = [[x, y], [x + w, y], [x, y + h], [x + w, y + h]];
    } else {
      const arr = (p.getState_Polygon().discretize && []) || [];
      pts = [];
    }
  } catch (e) { pts = null; }
  if (!pts || !pts.length) continue;
  add(pid, bb(pts));
}
const lines = await eda.pcb_PrimitiveLine.getAll();
out.counts.line = lines.length;
for (const l of lines) {
  let pid = null;
  try { pid = l.getState_ParentComponentPrimitiveId(); } catch (e) { pid = null; }
  if (!pid) continue;
  add(pid, bb([[l.getState_StartX(), l.getState_StartY()], [l.getState_EndX(), l.getState_EndY()]]));
}
const comps = await eda.pcb_PrimitiveComponent.getAll();
for (const c of comps) {
  const id = c.getState_PrimitiveId();
  for (const p of (await c.getAllPins()) || []) {
    const w = 2, h = 2;
    add(id, [p.getState_X() - w / 2, p.getState_Y() - h / 2, p.getState_X() + w / 2, p.getState_Y() + h / 2]);
  }
}
return out;
