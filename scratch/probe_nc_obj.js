// 回答"DRC 里 obj1Type=Track 的那些 obj1 到底是不是我们画的线"：
// 用 primitiveId 在 PrimitiveLine 里查，查不到就说明它属于别的对象（比如铺铜边界）。
const ids = __CLI__.args && __CLI__.args.ids ? __CLI__.args.ids : [];
const lines = await eda.pcb_PrimitiveLine.getAll();
const idx = {};
for (const l of lines) {
  const id = l.primitiveId || (l.getState_PrimitiveId && l.getState_PrimitiveId());
  if (id) idx[id] = { net: l.getState_Net(), layer: l.getState_Layer(), w: l.getState_LineWidth() };
}
const found = {};
const missing = [];
for (const id of ids) {
  if (idx[id]) found[id] = idx[id]; else missing.push(id);
}
let fills = null;
try {
  const f = await eda.pcb_PrimitiveFill.getAll();
  fills = (f || []).map((x) => ({ id: x.primitiveId, net: x.getState_Net && x.getState_Net(), layer: x.getState_Layer && x.getState_Layer() }));
} catch (e) { fills = "err:" + e.message; }
return { lineCount: lines.length, asked: ids.length, foundN: Object.keys(found).length, found: found, missing: missing.slice(0, 12), fills: fills };
