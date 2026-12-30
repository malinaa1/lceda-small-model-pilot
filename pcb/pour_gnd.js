// 正反面整板铺 GND：铺铜轮廓 = 板框内缩 12mil(0.3mm，板边间距)
// 关键：create() 只建"边框"，必须再对每个边框调 rebuildCopperRegion() 才会真正生成覆铜填充。
const box = [0, 0, 3450, 1350];
const inset = 12;
const [x0, y0, x1, y1] = box;

const made = [];
const errors = [];

for (const [layer, pourName] of [[1, 'GND_TOP'], [2, 'GND_BOT']]) {
  try {
    const poly = eda.pcb_MathPolygon.createPolygon(['R', x0 + inset, y0 + inset, x1 - inset, y1 - inset, 0, 0]);
    // create(net, layer, polygon, pourFillMethod?, preserveSilos?, pourName?, pourPriority?, lineWidth?)
    const p = await eda.pcb_PrimitivePour.create('GND', layer, poly, undefined, true, pourName, 0, 8);
    if (!p) { errors.push({ layer, msg: 'create returned undefined' }); continue; }
    const id = p.getState_PrimitiveId();
    let rebuild = 'void';
    try {
      const r = await p.rebuildCopperRegion();
      rebuild = r === undefined ? 'void' : (r ? 'ok' : 'null');
    } catch (e) {
      errors.push({ layer, step: 'rebuildCopperRegion', msg: String(e).slice(0, 200) });
    }
    let hasCopper = false;
    try { hasCopper = !!p.getCopperRegion(); } catch (e) { /* 未生成时可能抛错，属正常 */ }
    made.push({ layer, id, pourName, net: p.getState_Net(), rebuild, hasCopper });
  } catch (e) {
    errors.push({ layer, step: 'create', msg: String(e).slice(0, 200) });
  }
}

await eda.pcb_Document.save();
const all = await eda.pcb_PrimitivePour.getAll();
return { made, total: all.length, errors, saved: true };
