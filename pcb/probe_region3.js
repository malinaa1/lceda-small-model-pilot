const mp = eda.pcb_MathPolygon;
const poly = mp.createPolygon(["R", 0, -3000, 4200, 3000, 0, 0]);
const out = {};
try {
  const r = await eda.pcb_Document.getPrimitivesInRegion([poly]);
  const arr = Array.isArray(r) ? r : (r && r.items ? r.items : []);
  const kinds = {};
  for (const p of arr) {
    const t = p && p.getState_PrimitiveType ? p.getState_PrimitiveType() : "?";
    kinds[t] = (kinds[t] || 0) + 1;
  }
  out.asArray = { total: arr.length, kinds };
} catch (e) { out.errArray = String(e).slice(0, 150); }
try {
  out.w = mp.calculateBBoxWidth(poly);
  out.h = mp.calculateBBoxHeight(poly);
} catch (e) { out.bboxErr = String(e).slice(0, 120); }
return out;
