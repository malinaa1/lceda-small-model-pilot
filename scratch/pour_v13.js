const o = {};
const poly = eda.pcb_MathPolygon.createPolygon(['R', 196.4, 1471.5, 3069, 1593, 0, 0]);
const p = await eda.pcb_PrimitivePour.create('GND', 2, poly, 'solid', false, 'GND_BOT', 1, 0.2, false);
o.created = !!p;
if (p) {
  o.id = await p.getState_PrimitiveId();
  o.layer = await p.getState_Layer();
  o.net = await p.getState_Net();
  o.poly = JSON.stringify(await p.getState_ComplexPolygon());
}
try { await eda.pcb_Document.save(); o.saved = "ok"; } catch (e) { o.saved = String(e).slice(0, 60); }
return JSON.stringify(o).slice(0, 800);