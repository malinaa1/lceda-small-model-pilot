const all = await eda.pcb_PrimitivePolyline.getAll();
const oldIds = all.filter((p) => p.getState_Layer() === 11).map((p) => p.getState_PrimitiveId());
const pg = eda.pcb_MathPolygon.createPolygon(["R", 0, 0, 3450, 1350, 0, 0]);
const pl = await eda.pcb_PrimitivePolyline.create("", 11, pg, 5, false);
const newId = pl.getState_PrimitiveId();
const dropped = oldIds.filter((id) => id !== newId);
if (dropped.length) await eda.pcb_PrimitivePolyline.delete(dropped);
await eda.pcb_Document.save();
return { id: newId, dropped: dropped.length, src: pl.getState_Polygon().getSource() };
