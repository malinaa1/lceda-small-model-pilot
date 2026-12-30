const pours = await eda.pcb_PrimitivePour.getAll();
if (pours.length) await eda.pcb_PrimitivePour.delete(pours.map(function(p){return p.getState_PrimitiveId();}));
const fills = await eda.pcb_PrimitivePoured.getAll();
if (fills.length) await eda.pcb_PrimitivePoured.delete(fills.map(function(f){return f.getState_PrimitiveId();}));
for (const pair of [[1,'GND_TOP'],[2,'GND_BOT']]) {
  const poly = eda.pcb_MathPolygon.createPolygon(['R', 265, 1080, 2920, 810, 0, 0]);
  const p = await eda.pcb_PrimitivePour.create('GND', pair[0], poly, 'solid', false, pair[1], 0, 0.2);
  await p.rebuildCopperRegion();
}
await eda.pcb_Document.save();
var all = await eda.pcb_PrimitivePour.getAll();
var res = [];
for (var i = 0; i < all.length; i++) {
  var reg = await all[i].getCopperRegion();
  var f = reg ? await reg.getState_PourFills() : null;
  res.push({layer: all[i].getState_Layer(), fills: Array.isArray(f) ? f.length : -1});
}
return JSON.stringify(res);
