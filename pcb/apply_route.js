const a = __CLI__.args || {};
const segs = a.segments || [];
const vias = a.vias || [];
const width = Number(a.width || 10);
const viaHole = Number(a.viaHole || 12);
const viaDia = Number(a.viaDia || 24);
const created = { lines: 0, vias: 0 };
const errors = [];

for (const s of segs) {
  const [net, layer, x1, y1, x2, y2, w] = s;
  try {
    const line = await eda.pcb_PrimitiveLine.create(net, Number(layer), Number(x1), Number(y1), Number(x2), Number(y2), Number(w || width), false);
    if (line) created.lines++;
  } catch (e) {
    errors.push({ kind: "line", net, msg: String(e).slice(0, 120) });
  }
}
for (const v of vias) {
  // 注意：vias 的元素是 [net, layer, x, y] —— 少取一个字段就会把 layer 当 x 用，
  // 20 个过孔全被摆到 x≈1 的一条线上（实测就是这么翻车的）。
  const [net, layer, x, y] = v;
  try {
    const via = await eda.pcb_PrimitiveVia.create(net, Number(x), Number(y), viaHole, viaDia);
    if (via) created.vias++;
  } catch (e) {
    errors.push({ kind: "via", net, msg: String(e).slice(0, 120) });
  }
}
return { created, errors: errors.slice(0, 10), errorCount: errors.length };
