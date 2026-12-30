// 结论：Polyline 用左上角语义，Pour 用中心语义
const lines = await eda.pcb_PrimitivePolyline.getAll();
const olds = lines.filter(p=>p.getState_Layer()===11).map(p=>p.getState_PrimitiveId());
const pg = eda.pcb_MathPolygon.createPolygon(['R', 0, 0, 3450, 1350, 0, 0]);
const pl = await eda.pcb_PrimitivePolyline.create('', 11, pg, 5, false);
const nid = pl.getState_PrimitiveId();
const drop = olds.filter(id=>id!==nid);
if (drop.length) await eda.pcb_PrimitivePolyline.delete(drop);
await eda.pcb_Document.save();
const pours = await eda.pcb_PrimitivePour.getAll();
const info = [];
for (const p of pours) { info.push({name:p.getState_PourName(), layer:p.getState_Layer()}); }
return {outlineFrom: olds, outlineNew: nid, src: pl.getState_Polygon().getSource(), pours: info};
