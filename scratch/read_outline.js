const pls = await eda.pcb_PrimitivePolyline.getAll();
const out = [];
for (const pl of pls) {
  if (pl.getState_Layer() !== 11) continue;
  const ids = pl.getState_PrimitiveId();
  let pts = null;
  try { pts = pl.getState_Points ? pl.getState_Points() : null; } catch (e) { pts = null; }
  out.push({ id: ids, layer: pl.getState_Layer(), pts: pts, src: pl.getState_Source ? pl.getState_Source() : null });
}
return out;
