// 实验：EDA 会不会把"同网、同层、共端点、共线"的两条线段自动合并成一条？
// 如果会，那么"在 T 型接头处打断"这招就会被 EDA 撤销，必须换策略。
const y0 = -6000, x0 = 6000;
const before = (await eda.pcb_PrimitiveLine.getAll()).length;
const a = await eda.pcb_PrimitiveLine.create("", 2, x0, y0, x0 + 100, y0, 6, false);
const b = await eda.pcb_PrimitiveLine.create("", 2, x0 + 100, y0, x0 + 200, y0, 6, false);
const after = (await eda.pcb_PrimitiveLine.getAll()).length;
const mine = (await eda.pcb_PrimitiveLine.getAll()).filter((l) => Math.abs(l.getState_StartY() - y0) < 1);
return {
  before: before, after: after, delta: after - before,
  segments: mine.map((l) => [l.getState_StartX(), l.getState_EndX(), l.getState_LineWidth()]),
};
