// 铺铜与板框 1:1 完全一致（不留内缩），正反两层整体铺 GND
// 之前的坑：inset=10 与 "R" 的参数语义叠在一起，容易铺歪；这次 inset=0，
// 且 (0,0)-(3450,1350) 两种语义（对角点 / x,y,w,h）重合，不存在歧义。
const box = [0, 0, 3450, 1350];
const [x0, y0, x1, y1] = box;
const made = [];
const errors = [];

// 先清掉旧的 GND 铺铜，避免叠了多层看不见
try {
  const olds = await eda.pcb_PrimitivePour.getAll();
  const kill = olds.map((p) => p.getState_PrimitiveId());
  if (kill.length) await eda.pcb_PrimitivePour.delete(kill);
  errors.push({ step: "clearedOld", count: kill.length });
} catch (e) { errors.push({ step: "clear", msg: String(e).slice(0, 160) }); }

for (const layer of [1, 2]) {
  try {
    const poly = eda.pcb_MathPolygon.createPolygon(["R", x0, y0, x1, y1, 0, 0]);
    const p = await eda.pcb_PrimitivePour.create("GND", layer, poly);
    if (p) made.push({ layer, id: p.getState_PrimitiveId() }); else errors.push({ layer, msg: "null" });
  } catch (e) { errors.push({ layer, msg: String(e).slice(0, 160) }); }
}

let rebuilt = "n/a";
try { rebuilt = await eda.pcb_PrimitivePour.rebuildAllCopperRegions(); } catch (e) { errors.push({ step: "rebuildAll", msg: String(e).slice(0, 160) }); }

const all = await eda.pcb_PrimitivePour.getAll();
const state = all.map((p) => ({ id: p.getState_PrimitiveId(), layer: p.getState_Layer ? p.getState_Layer() : null }));
const save = await eda.pcb_Document.save();
return { pours: made, total: all.length, state, rebuilt: rebuilt === undefined ? "void" : rebuilt, save, errors };
