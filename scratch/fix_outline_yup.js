// 根因：R 的 (x,y) 是顶边起点，高度朝 -y 方向生长
// 器件在 y 90..1160（正Y），板框顶边应设在 y=1350 向下长到 0
const lines = await eda.pcb_PrimitivePolyline.getAll();
const olds = lines.filter(p=>p.getState_Layer()===11).map(p=>p.getState_PrimitiveId());
const pg = eda.pcb_MathPolygon.createPolygon(['R', 0, 1350, 3450, 1350, 0, 0]);
const pl = await eda.pcb_PrimitivePolyline.create('', 11, pg, 5, false);
const nid = pl.getState_PrimitiveId();
const drop = olds.filter(id=>id!==nid);
if (drop.length) await eda.pcb_PrimitivePolyline.delete(drop);

const pours = await eda.pcb_PrimitivePour.getAll();
if (pours.length) await eda.pcb_PrimitivePour.delete(pours.map?pours.map(p=>p.getState_PrimitiveId()):[]);
const fills = await eda.pcb_PrimitivePoured.getAll();
if (fills.length) await eda.pcb_PrimitivePoured.delete(fills.map(f=>f.getState_PrimitiveId()));

const made = [];
for (const [layer, name] of [[1,'GND_TOP'],[2,'GND_BOT']]) {
  const poly = eda.pcb_MathPolygon.createPolygon(['R', 12, 1338, 3426, 1326, 0, 0]);
  const p = await eda.pcb_PrimitivePour.create('GND', layer, poly, undefined, true, name, 0, 8);
  await p.rebuildCopperRegion();
  made.push({layer, name, id: p.getState_PrimitiveId()});
}
await eda.pcb_Document.save();
return {outline: nid, src: pl.getState_Polygon().getSource(), pours: made};
