// 1) 删掉刚才的测试方块(文档层13) 2) 把板框按实测偏移上移 1160mil 3) 保存
const all = await eda.pcb_PrimitivePolyline.getAll();
const kill = all.filter((p) => p.getState_Layer() === 13).map((p) => p.getState_PrimitiveId());
if (kill.length) await eda.pcb_PrimitivePolyline.delete(kill);

const oldIds = all.filter((p) => p.getState_Layer() === 11).map((p) => p.getState_PrimitiveId());
const pg = eda.pcb_MathPolygon.createPolygon(["R", 0, -1160, 3450, 190, 0, 0]);
const pl = await eda.pcb_PrimitivePolyline.create("", 11, pg, 5, false);
const newId = pl.getState_PrimitiveId();
const dropped = oldIds.filter((id) => id !== newId);
if (dropped.length) await eda.pcb_PrimitivePolyline.delete(dropped);

const doc = await eda.pcb_Document.getCurrentDocumentInfo ? null : null;
const save = await eda.pcb_Document.save ? await eda.pcb_Document.save() : 'no save';
return { killed13: kill.length, newOutline: newId, dropped: dropped.length, save };
