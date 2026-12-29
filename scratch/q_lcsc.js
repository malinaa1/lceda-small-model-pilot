// 按 C 编号取器件详情（含引脚定义），用于确认 SOT-23-5 这类多脚器件的真实引脚顺序。
// 用法：invoke --code-file scratch/q_lcsc.js --args '{"ids":["C47773"]}'
const ids = (__CLI__ && __CLI__.args && __CLI__.args.ids) || ["C47773"];
let raw;
try {
  raw = await eda.lib_Device.getByLcscIds(ids);
} catch (e) {
  return { error: String(e && e.message || e), ids };
}
const arr = Array.isArray(raw) ? raw : [raw];
return arr.filter(Boolean).map(x => ({
  keys: Object.keys(x),
  lcsc: x.supplierId || x.lcsc || x.lcscId,
  name: x.name,
  footprint: x.footprint && (x.footprint.name || x.footprint),
  pinNames: (x.pins || x.pinList || []).map(p => ({
    num: p.number !== undefined ? p.number : p.pinNumber,
    name: p.name,
    type: p.type,
    pos: p.position ? [p.position.x, p.position.y] : (p.x !== undefined ? [p.x, p.y] : null),
  })),
}));
