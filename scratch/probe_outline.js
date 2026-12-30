const tries = [];
const variants = [
  ["R", 0, -1800, 3900, 1800, 0, 0],
  ["R", 0, -1800, 3900, 0, 1800, 0],
  ["R", 0, -1800, 1800, 3900, 0, 0],
  ["R", 0, -1800, 3900, 1800, 2, 0],
];
for (const v of variants) {
  try {
    const p = eda.pcb_MathPolygon.createPolygon(v);
    const rec = { input: v, ok: !!p };
    if (p) {
      rec.source = p.getSource();
      try { rec.bbox = p.getBoundingBox && p.getBoundingBox(); } catch (e) { rec.bbox_err = String(e).slice(0, 60); }
      try { rec.area = p.getArea && p.getArea(); } catch (e) { rec.area_err = String(e).slice(0, 60); }
    }
    tries.push(rec);
  } catch (e) {
    tries.push({ input: v, err: String(e).slice(0, 120) });
  }
}
// 再看当前板框折线的多边形真实 bbox
const polys = await eda.pcb_PrimitivePolyline.getAll();
const cur = [];
for (const pl of polys.filter((x) => x.getState_Layer() === 11)) {
  const p = pl.getState_Polygon();
  cur.push({ src: p.getSource(), bbox: (function () { try { return p.getBoundingBox(); } catch (e) { return null; } })() });
}
return { tries, cur };
