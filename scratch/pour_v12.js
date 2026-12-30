const o = {};
const ps = await eda.pcb_PrimitivePour.getAll();
const keep = [];
const del = [];
for (const p of ps) {
  const n = await p.getState_PourName();
  const id = await p.getState_PrimitiveId();
  if (n === "GND_TOP" || n === "GND_BOT") { del.push(id); } else { keep.push({ id: id, name: n, layer: await p.getState_Layer() }); }
}
o.del = del; o.keep = keep;
if (del.length) await eda.pcb_PrimitivePour.delete(del);
// widen the surviving pour to full board inset 25
const poly = eda.pcb_MathPolygon.createPolygon(['R', 196.4, 1471.5, 3069, 1593, 0, 0]);
for (const p of await eda.pcb_PrimitivePour.getAll()) {
  await p.setState_ComplexPolygon(poly);
  o.setTo = JSON.stringify(await p.getState_ComplexPolygon());
}
try { await eda.pcb_Document.save(); o.saved = "ok"; } catch (e) { o.saved = String(e).slice(0, 80); }
return JSON.stringify(o).slice(0, 1200);