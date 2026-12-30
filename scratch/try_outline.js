const tries = [
  ["neg-cross-zero", [0, -1650, 3300, 1550]],
  ["neg-small", [0, -1650, 3300, 60]],
  ["pos", [0, 0, 3300, 1600]],
  ["pos-offset", [0, 100, 3300, 1700]],
];
const out = [];
const made = [];
for (const [name, c] of tries) {
  try {
    const poly = eda.pcb_MathPolygon.createPolygon(["R", c[0], c[1], c[2], c[3], 0, 0]);
    const pl = await eda.pcb_PrimitivePolyline.create("", 11, poly, 5, false);
    made.push(pl.getState_PrimitiveId());
    out.push({ name, ok: true, src: pl.getState_Polygon().getSource() });
  } catch (e) {
    out.push({ name, ok: false, err: String(e && e.message || e) });
  }
}
if (made.length) await eda.pcb_PrimitivePolyline.delete(made);
return { out, cleaned: made.length };
