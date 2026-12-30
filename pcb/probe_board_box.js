const doc = eda.pcb_Document;
const names = [];
let o = doc;
while (o && o !== Object.prototype) {
  for (const k of Object.getOwnPropertyNames(o)) {
    if (typeof doc[k] === "function" && /board|outline|bound|size|region/i.test(k)) names.push(k);
  }
  o = Object.getPrototypeOf(o);
}
const out = { candidates: [...new Set(names)] };
for (const k of out.candidates.slice(0, 8)) {
  try {
    const v = await doc[k]();
    out[k] = typeof v === "object" ? JSON.stringify(v).slice(0, 200) : v;
  } catch (e) {
    out[k] = "ERR " + String(e).slice(0, 80);
  }
}
// 再看板框 polyline 的点
const pls = await eda.pcb_PrimitivePolyline.getAll();
const one = pls.find((p) => p.getState_Layer() === 11);
if (one) {
  out.polylineMethods = Object.getOwnPropertyNames(Object.getPrototypeOf(one)).filter((n) => /State|Point|Source/i.test(n));
  try { out.points = JSON.stringify(one.getState_Polygon().getPoints ? one.getState_Polygon().getPoints() : null).slice(0, 300); } catch (e) { out.points = "ERR"; }
  try { out.startEnd = [one.getState_StartX ? one.getState_StartX() : null, one.getState_StartY ? one.getState_StartY() : null]; } catch (e) {}
}
return out;
