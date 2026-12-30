const ps = await eda.pcb_PrimitivePour.getAll();
const r = [];
for (const p of ps) {
  const name = await p.getState_PourName();
  const poly = await eda.pcb_MathPolygon.createPolygon(["R", 221.4, 1446.5, 3019, 1543, 0, 0]);
  await p.setState_ComplexPolygon(poly);
  r.push({ name, layer: await p.getState_Layer() });
}
await eda.pcb_Document.save();
return JSON.stringify(r);
