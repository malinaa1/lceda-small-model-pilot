const mp = eda.pcb_MathPolygon;
const out = { factories: Object.getOwnPropertyNames(Object.getPrototypeOf(mp)).filter(n => /create|from|rect|box/i.test(n)) };
let poly = null;
try {
  poly = mp.createPolygon(["R", 0, -3000, 4200, 3000, 0, 0]);
  out.made = true;
} catch (e) { out.made = "ERR " + String(e).slice(0, 120); }
if (poly) {
  try { out.src = JSON.stringify(poly.getSource()).slice(0, 200); } catch (e) { out.src = "ERR"; }
  try {
    const r = await eda.pcb_Document.getPrimitivesInRegion(poly);
    const arr = Array.isArray(r) ? r : (r && r.items ? r.items : []);
    const kinds = {};
    for (const p of arr) {
      const t = p && p.getState_PrimitiveType ? p.getState_PrimitiveType() : "?";
      kinds[t] = (kinds[t] || 0) + 1;
    }
    out.insideIntendedBox = { total: arr.length, kinds };
  } catch (e) { out.regionErr = String(e).slice(0, 200); }
}
return out;
