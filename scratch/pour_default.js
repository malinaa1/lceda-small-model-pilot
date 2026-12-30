// R 是两对角点语义；铺铜改用默认间距（不显式传 lineWidth）
const pours = await eda.pcb_PrimitivePour.getAll();
if (pours.length) await eda.pcb_PrimitivePour.delete(pours.map(p=>p.getState_PrimitiveId()));
const fills = await eda.pcb_PrimitivePoured.getAll();
if (fills.length) await eda.pcb_PrimitivePoured.delete(fills.map(f=>f.getState_PrimitiveId()));
const made = [];
for (const [layer, name] of [[1,'GND_TOP'],[2,'GND_BOT']]) {
  const poly = eda.pcb_MathPolygon.createPolygon(['R', 12, 12, 3438, 1338, 0, 0]);
  const p = await eda.pcb_PrimitivePour.create('GND', layer, poly, undefined, true, name, 0);
  try { await p.rebuildCopperRegion(); } catch(e) { made.push({err:String(e).slice(0,80)}); }
  made.push({layer, name, id: p.getState_PrimitiveId()});
}
await eda.pcb_Document.save();
return made;
