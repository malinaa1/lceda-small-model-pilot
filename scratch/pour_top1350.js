const pours = await eda.pcb_PrimitivePour.getAll();
if (pours.length) await eda.pcb_PrimitivePour.delete(pours.map(p=>p.getState_PrimitiveId()));
const fills = await eda.pcb_PrimitivePoured.getAll();
if (fills.length) await eda.pcb_PrimitivePoured.delete(fills.map(f=>f.getState_PrimitiveId()));
const made = [];
for (const [layer, name] of [[1,'GND_TOP'],[2,'GND_BOT']]) {
  const poly = eda.pcb_MathPolygon.createPolygon(['R', 12, 1338, 3426, 1326, 0, 0]);
  const p = await eda.pcb_PrimitivePour.create('GND', layer, poly, undefined, true, name, 0);
  await p.rebuildCopperRegion();
  made.push({layer, name});
}
await eda.pcb_Document.save();
return made;
