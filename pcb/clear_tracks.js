const lines = await eda.pcb_PrimitiveLine.getAll();
const ids = lines.map((l) => l.getState_PrimitiveId());
if (ids.length) await eda.pcb_PrimitiveLine.delete(ids);
const vias = await eda.pcb_PrimitiveVia.getAll();
const vids = vias.map((v) => v.getState_PrimitiveId());
if (vids.length) await eda.pcb_PrimitiveVia.delete(vids);
// 铺铜也要清：否则每轮 build 都会在板上叠一层 GND 覆铜
const pours = await eda.pcb_PrimitivePour.getAll();
const pids = pours.map((p) => p.getState_PrimitiveId());
if (pids.length) await eda.pcb_PrimitivePour.delete(pids);
return { clearedLines: ids.length, clearedVias: vids.length, clearedPours: pids.length };
