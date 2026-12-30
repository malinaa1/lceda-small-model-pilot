// 用 getPrimitivesInRegion 反查板框 polyline 的真实位置
const doc = eda.pcb_Document;
const regions = {
  upper: [[0, -3000], [4200, 0]],
  lower: [[0, -6000], [4200, -3000]],
};
const out = {};
for (const k of Object.keys(regions)) {
  try {
    const r = await doc.getPrimitivesInRegion(regions[k]);
    const arr = Array.isArray(r) ? r : (r && r.items ? r.items : []);
    const kinds = {};
    for (const p of arr) {
      const t = p && p.getState_PrimitiveType ? p.getState_PrimitiveType() : typeof p;
      kinds[t] = (kinds[t] || 0) + 1;
    }
    out[k] = { total: arr.length, kinds };
  } catch (e) {
    out[k] = "ERR " + String(e).slice(0, 120);
  }
}
return out;
