const o = {};
// 1) delete all existing pours
try {
  const ps = await eda.pcb_PrimitivePour.getAll();
  const ids = [];
  for (const p of ps) ids.push(await p.getState_PrimitiveId());
  o.deleted = ids;
  if (ids.length) await eda.pcb_PrimitivePour.delete(ids);
} catch (e) { o.delErr = String(e).slice(0, 120); }

// 2) build explicit-corner polygon (board inset 25mil)
const x0 = 196.4, x1 = 3265.4, y0 = 1471.5, y1 = -121.5;
const pts = [x0, y0, "L", x1, y0, "L", x1, y1, "L", x0, y1, "L", x0, y0];
let poly;
try {
  poly = eda.pcb_MathPolygon.createPolygon(pts);
  o.polySrc = JSON.stringify(await poly.getSource()).slice(0, 200);
} catch (e) { o.polyErr = String(e).slice(0, 150); }

let out = {};
try {
  const t = await eda.pcb_PrimitivePour.create('GND', 1, poly, 'solid', false, 'GND_TOP', 0, 0.2, false);
  out.top = t ? JSON.stringify(await t.getState_ComplexPolygon()).slice(0, 300) : "null";
} catch (e) { out.topErr = String(e).slice(0, 150); }
try {
  const b = await eda.pcb_PrimitivePour.create('GND', 2, poly, 'solid', false, 'GND_BOT', 0, 0.2, false);
  out.bot = b ? "ok" : "null";
} catch (e) { out.botErr = String(e).slice(0, 150); }
o.pours = out;
try { await eda.pcb_Document.save(); o.saved = "ok"; } catch (e) { o.saved = String(e).slice(0, 80); }
return JSON.stringify(o).slice(0, 2000);