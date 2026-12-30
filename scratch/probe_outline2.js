const out = [];
const variants = [
  ["R", 0, -1800, 3900, 1800, 0, 0],
  ["R", 0, -1800, 3900, 1800, 0],
];
for (const v of variants) {
  try {
    const p = eda.pcb_MathPolygon.createPolygon(v);
    out.push({
      input: v,
      src: p.getSource(),
      w: eda.pcb_MathPolygon.calculateWidth(p),
      h: eda.pcb_MathPolygon.calculateHeight(p),
      bw: eda.pcb_MathPolygon.calculateBBoxWidth(p),
      bh: eda.pcb_MathPolygon.calculateBBoxHeight(p),
      center: p.getCenter(),
    });
  } catch (e) {
    out.push({ input: v, err: String(e).slice(0, 100) });
  }
}
const cur = [];
for (const pl of (await eda.pcb_PrimitivePolyline.getAll()).filter((x) => x.getState_Layer() === 11)) {
  const p = pl.getState_Polygon();
  cur.push({
    src: p.getSource(),
    w: eda.pcb_MathPolygon.calculateWidth(p),
    h: eda.pcb_MathPolygon.calculateHeight(p),
    center: p.getCenter(),
  });
}
return { out, cur };
