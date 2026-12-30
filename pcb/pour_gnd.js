const box = [0, 0, 3450, 1350];
const inset = 10;
const [x0, y0, x1, y1] = box;
const w = x1 - x0 - 2 * inset;
const h = y1 - y0 - 2 * inset;
const made = [];
const errors = [];
for (const layer of [1, 2]) {
  try {
    const poly = eda.pcb_MathPolygon.createPolygon(["R", x0 + inset, y0 + inset, w, h, 0, 0]);
    const p = await eda.pcb_PrimitivePour.create("GND", layer, poly);
    if (p) made.push({ layer, id: p.getState_PrimitiveId() }); else errors.push({ layer, msg: "null" });
  } catch (e) { errors.push({ layer, msg: String(e).slice(0, 160) }); }
}
let rebuilt;
try { rebuilt = await eda.pcb_PrimitivePour.rebuildAllCopperRegions(); } catch (e) { errors.push({ layer: "rebuild", msg: String(e).slice(0,160) }); }
const all = await eda.pcb_PrimitivePour.getAll();
return { pours: made, total: all.length, rebuilt: rebuilt === undefined ? "void" : rebuilt, errors };


