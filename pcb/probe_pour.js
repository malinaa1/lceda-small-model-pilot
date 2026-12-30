const poly = eda.pcb_MathPolygon.createPolygon(["R", 0, -2300, 3900, 2300, 0, 0]);
const tries = [];
const attempts = [
  ["net,layer,poly", () => eda.pcb_PrimitivePour.create("GND", 1, poly)],
  ["net,layer,poly,0", () => eda.pcb_PrimitivePour.create("GND", 1, poly, 0)],
];
for (const [tag, fn] of attempts) {
  try {
    const r = await fn();
    tries.push({ tag, ok: !!r, id: r && r.getState_PrimitiveId ? r.getState_PrimitiveId() : String(r).slice(0, 80) });
    if (r && r.getState_PrimitiveId) {
      const id = r.getState_PrimitiveId();
      const info = {
        layer: r.getState_Layer ? r.getState_Layer() : null,
        net: r.getState_Net ? r.getState_Net() : null,
      };
      tries.push({ tag: tag + ":info", info });
      await eda.pcb_PrimitivePour.delete([id]);
      tries.push({ tag: tag + ":deleted", ok: true });
    }
  } catch (e) {
    tries.push({ tag, err: String(e).slice(0, 200) });
  }
}
return tries;
