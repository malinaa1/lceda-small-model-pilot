const existing = await eda.pcb_PrimitivePolyline.getAll();
const old = existing.filter((pl) => pl.getState_Layer() === 11).map((pl) => pl.getState_PrimitiveId());
if (old.length) await eda.pcb_PrimitivePolyline.delete(old);

const p = eda.pcb_MathPolygon.createPolygon(["R", 0, -1800, 3900, 1800, 0, 0]);
const pl = await eda.pcb_PrimitivePolyline.create("", 11, p, 5, false);
const q = pl.getState_Polygon();
return {
  created: pl.getState_PrimitiveId(),
  srcIn: p.getSource(),
  srcStored: q.getSource(),
  wStored: eda.pcb_MathPolygon.calculateWidth(q),
  hStored: eda.pcb_MathPolygon.calculateHeight(q),
};
