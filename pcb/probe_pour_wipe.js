// 隔离测试：到底是"建铺铜"还是"重建铜区"把已有走线抹掉了
const out = { steps: [] };
async function count(tag) {
  const ls = await eda.pcb_PrimitiveLine.getAll();
  const ps = await eda.pcb_PrimitivePour.getAll();
  out.steps.push({ tag, lines: ls.length, pours: ps.length });
}
await count("start");

// 造 3 条测试线（GND，顶层，板内空白处）
const ids = [];
for (let k = 0; k < 3; k++) {
  const y = -300 - k * 60;
  const l = await eda.pcb_PrimitiveLine.create("GND", 1, 300, y, 900, y, 12, false);
  if (l) ids.push(l.getState_PrimitiveId());
}
await count("after 3 test lines");

const poly = eda.pcb_MathPolygon.createPolygon(["R", 8, -2892, 4084, 2884, 0, 0]);
const pour = await eda.pcb_PrimitivePour.create("GND", 1, poly);
await count("after pour create");

await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await count("after rebuild");

if (pour) await eda.pcb_PrimitivePour.delete([pour.getState_PrimitiveId()]);
await count("after pour delete");

// 清掉测试线
if (ids.length) await eda.pcb_PrimitiveLine.delete(ids);
await count("after cleanup");
return out;
