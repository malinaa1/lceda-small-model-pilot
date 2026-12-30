// 清掉所有非板框层的遗留轮廓，只保留一块板框；然后回读各层数量
const all = await eda.pcb_PrimitivePolyline.getAll();
const before = all.map((p) => p.getState_Layer());
const kill = all.filter((p) => p.getState_Layer() !== 11).map((p) => p.getState_PrimitiveId());
if (kill.length) await eda.pcb_PrimitivePolyline.delete(kill);
const after = await eda.pcb_PrimitivePolyline.getAll();
const info = after.map((p) => {
  let src = null;
  try { src = p.getState_Polygon().getSource(); } catch (e) { src = null; }
  return { layer: p.getState_Layer(), src };
});
const save = await eda.pcb_Document.save();
return { before, killed: kill.length, after: info, save };
