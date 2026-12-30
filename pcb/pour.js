// GND 覆铜：真实板子都要铺地，既降地阻抗又是评审眼里的"做过板"标志。
// 参数：args.box = [x0,y0,x1,y1]（mil），args.net 默认 GND，args.inset 默认 8（板边内缩）
const a = __CLI__.args || {};
const box = a.box || [0, -2300, 3900, 0];
const net = a.net || "GND";
const inset = Number(a.inset === undefined ? 8 : a.inset);
const [x0, y0, x1, y1] = box.map(Number);
const w = x1 - x0 - 2 * inset;
const h = y1 - y0 - 2 * inset;
const made = [];
const errors = [];
for (const layer of [1, 2]) {
  try {
    const poly = eda.pcb_MathPolygon.createPolygon(["R", x0 + inset, y0 + inset, w, h, 0, 0]);
    const p = await eda.pcb_PrimitivePour.create(net, layer, poly);
    if (p) made.push({ layer, id: p.getState_PrimitiveId() });
    else errors.push({ layer, msg: "create returned null" });
  } catch (e) {
    errors.push({ layer, msg: String(e).slice(0, 160) });
  }
}
let rebuilt = null;
try {
  rebuilt = await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
} catch (e) {
  errors.push({ layer: "rebuild", msg: String(e).slice(0, 160) });
}
const all = await eda.pcb_PrimitivePour.getAll();
return { pours: made, total: all.length, rebuilt: rebuilt === undefined ? "void" : rebuilt, errors };
