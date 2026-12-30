function keys(o) {
  const out = new Set();
  let p = o;
  while (p && p !== Object.prototype) {
    for (const k of Object.getOwnPropertyNames(p)) if (typeof o[k] === "function") out.add(k);
    p = Object.getPrototypeOf(p);
  }
  return [...out];
}
const res = {};
res.MathPolygon = keys(eda.pcb_MathPolygon);
try { res.PrimitivePolyline = keys(eda.pcb_PrimitivePolyline); } catch (e) { res.PrimitivePolyline = String(e); }
try { res.MathPoint = keys(eda.pcb_MathPoint); } catch (e) { res.MathPoint = null; }
try { res.MathLine = keys(eda.pcb_MathLine); } catch (e) { res.MathLine = null; }
// 试：用点集建多边形
const p = eda.pcb_MathPolygon.createPolygon(["R", 0, -1800, 3900, 1800, 0, 0]);
res.sampleSource = p.getSource();
res.sampleKeys = keys(p);
res.sampleAttrs = (function () {
  const o = {};
  for (const k of res.sampleKeys) {
    if (!k.startsWith("get")) continue;
    try { const v = p[k](); if (typeof v !== "object") o[k] = v; } catch (e) { o[k] = "ERR"; }
  }
  return o;
})();
return res;
