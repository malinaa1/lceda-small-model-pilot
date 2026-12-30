const p = eda.pcb_MathPolygon.createPolygon(["R", 0, -1800, 3900, 1800, 0, 0]);
const src = p.getSource();
let disc = null;
try { disc = p.discretize(); } catch (e) { disc = String(e).slice(0, 80); }
const poly = (await eda.pcb_PrimitivePolyline.getAll()).filter((x) => x.getState_Layer() === 11);
const back = [];
for (const pl of poly) {
  const q = pl.getState_Polygon();
  let d = null;
  try { d = q.discretize(); } catch (e) { d = String(e).slice(0, 80); }
  back.push({ src: q.getSource(), w: eda.pcb_MathPolygon.calculateWidth(q), h: eda.pcb_MathPolygon.calculateHeight(q), disc: d });
}
return { src, disc, back };
