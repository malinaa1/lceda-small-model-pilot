// 三个对照实验，一次问清"程序化建线时 EDA 怎么处理 T 型接头"
// 实验区 y = -6000 ~ -7600 之间，板框是 (0..3300, -2400..0)，这里在板外，不影响 DRC。
const out = {};
const L1 = 2, W = 6;

async function count() { return (await eda.pcb_PrimitiveLine.getAll()).length; }
async function near(y0) {
  const all = await eda.pcb_PrimitiveLine.getAll();
  return all.filter((l) => Math.abs(l.getState_StartY() - y0) < 400 || Math.abs(l.getState_EndY() - y0) < 400)
    .map((l) => [l.getState_StartX(), l.getState_StartY(), l.getState_EndX(), l.getState_EndY()]);
}

// A：直干 + 垂直支线压在干中间 —— EDA 会不会把干打断？
const aBefore = await count();
await eda.pcb_PrimitiveLine.create("", L1, 6000, -6300, 6300, -6300, W, false);
await eda.pcb_PrimitiveLine.create("", L1, 6150, -6300, 6150, -6450, W, false);
out.A = { delta: (await count()) - aBefore, segs: await near(-6300) };

// B：先把干拆成两段（共线），再在拆分点上挂支线 —— 拆分点会不会被合并掉？
const bBefore = await count();
await eda.pcb_PrimitiveLine.create("", L1, 6000, -6800, 6150, -6800, W, false);
await eda.pcb_PrimitiveLine.create("", L1, 6150, -6800, 6300, -6800, W, false);
const bMid = (await count()) - bBefore;
await eda.pcb_PrimitiveLine.create("", L1, 6150, -6800, 6150, -6950, W, false);
out.B = { trunkAfterSplit: bMid, delta: (await count()) - bBefore, segs: await near(-6800) };

// C：拆分点做 2mil 折线（非共线）再挂支线 —— 顶点能不能保住？
const cBefore = await count();
await eda.pcb_PrimitiveLine.create("", L1, 6000, -7300, 6150, -7300, W, false);
await eda.pcb_PrimitiveLine.create("", L1, 6150, -7300, 6150, -7298, W, false);
await eda.pcb_PrimitiveLine.create("", L1, 6150, -7298, 6300, -7298, W, false);
await eda.pcb_PrimitiveLine.create("", L1, 6150, -7300, 6150, -7450, W, false);
out.C = { delta: (await count()) - cBefore, segs: await near(-7300) };

out.total = await count();
return out;
