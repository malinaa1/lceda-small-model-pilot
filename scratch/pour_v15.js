const o = {};
// clear
const del = [];
for (const p of await eda.pcb_PrimitivePour.getAll()) del.push(await p.getState_PrimitiveId());
if (del.length) await eda.pcb_PrimitivePour.delete(del);

const x0 = 196.4, x1 = 3265.4, y0 = 1471.5, y1 = -121.5;
const pts = [x0, y0, "L", x1, y0, "L", x1, y1, "L", x0, y1, "L", x0, y0, "L"];
let poly;
try {
  poly = eda.pcb_MathPolygon.createPolygon(pts);
  o.src = JSON.stringify(await poly.getSource()).slice(0, 300);
} catch (e) { o.polyErr = String(e).slice(0, 200); }
try {
  const t = await eda.pcb_PrimitivePour.create('GND', 1, poly, 'solid', false, 'GND_TOP', 1, 0.2, false);
  o.top = t ? JSON.stringify(await t.getState_ComplexPolygon()) : "null";
} catch (e) { o.topErr = String(e).slice(0, 200); }
try {
  const b = await eda.pcb_PrimitivePour.create('GND', 2, poly, 'solid', false, 'GND_BOT', 1, 0.2, false);
  o.bot = b ? "ok" : "null";
} catch (e) { o.botErr = String(e).slice(0, 200); }
await eda.pcb_Document.save();
return JSON.stringify(o).slice(0, 1200);