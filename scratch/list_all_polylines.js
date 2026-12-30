const all = await eda.pcb_PrimitivePolyline.getAll();
const out = [];
for (const pl of all) {
  let src = null;
  try { src = pl.getState_Polygon().getSource(); } catch (e) { src = null; }
  out.push({ id: pl.getState_PrimitiveId(), layer: pl.getState_Layer(), w: pl.getState_LineWidth(), src });
}
return out;
