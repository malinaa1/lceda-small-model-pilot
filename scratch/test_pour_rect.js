const o = {};
const poly = eda.pcb_MathPolygon.createPolygon(['R', 800, 400, 800, 600, 0, 0]);
const pour = await eda.pcb_PrimitivePour.create('GND', 1, poly, 'solid', false, 'TEST_RECT', 3, 0.2, false);
o.created = pour ? "yes" : "no";
if (pour) {
  o.pid = await pour.getState_PrimitiveId();
  o.poly = JSON.stringify(await pour.getState_ComplexPolygon());
  o.prio = await pour.getState_PourPriority();
}
try { await eda.pcb_Document.save(); o.saved = "ok"; } catch (e) { o.saved = String(e).slice(0, 80); }
return JSON.stringify(o).slice(0, 1200);