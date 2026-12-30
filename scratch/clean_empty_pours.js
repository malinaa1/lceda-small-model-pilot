// 清理：只保留真正有覆铜填充的 pour 边框，删掉历史上留下的空边框
const all = await eda.pcb_PrimitivePour.getAll();
const rows = all.map((p) => {
  let copper = false;
  try { copper = !!p.getCopperRegion(); } catch (e) { copper = false; }
  return {
    id: p.getState_PrimitiveId(), layer: p.getState_Layer(), net: p.getState_Net(),
    name: p.getState_PourName(), priority: p.getState_PourPriority(), copper,
  };
});
const empty = rows.filter((r) => !r.copper).map((r) => r.id);
if (empty.length) await eda.pcb_PrimitivePour.delete(empty);
await eda.pcb_Document.save();
const left = await eda.pcb_PrimitivePour.getAll();
return { before: rows, deletedEmpty: empty.length, after: left.length };
