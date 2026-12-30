const pours = await eda.pcb_PrimitivePour.getAll();
if (pours.length) await eda.pcb_PrimitivePour.delete(pours.map(function(p){return p.getState_PrimitiveId();}));
const fills = await eda.pcb_PrimitivePoured.getAll();
if (fills.length) await eda.pcb_PrimitivePoured.delete(fills.map(function(f){return f.getState_PrimitiveId();}));
const made = [];
for (const pair of [[1,'GND_TOP'],[2,'GND_BOT']]) {
  const layer = pair[0], name = pair[1];
  const poly = eda.pcb_MathPolygon.createPolygon(['R', 12, 1338, 3426, 1326, 0, 0]);
  const p = await eda.pcb_PrimitivePour.create('GND', layer, poly, 'solid', false, name, 0, 0.2);
  await p.rebuildCopperRegion();
  const reg = await p.getCopperRegion();
  const f = await reg.getState_PourFills();
  made.push({layer: layer, name: name, silos: p.getState_PreserveSilos(), fills: Array.isArray(f) ? f.length : 0});
}
await eda.pcb_Document.save();
return JSON.stringify(made, null, 1);
