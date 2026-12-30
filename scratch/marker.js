// 打一根"记号线"：在板外空白处画一条孤立短线，用来测试命令是否被重复执行。
// 判定：只在空白处画 1 条，若空闲后变成 2 条以上，说明桥在重放/排队我们的写命令。
const x = 5000, y = -5000;   // 远在板外，不会碰到任何东西
const line = await eda.pcb_PrimitiveLine.create("", 2, x, y, x + 100, y, 6, false);
const all = await eda.pcb_PrimitiveLine.getAll();
const mine = all.filter((l) => Math.abs(l.getState_StartY() - y) < 1 && Math.abs(l.getState_StartX() - x) < 1);
return { created: !!line, markers: mine.length, total: all.length };
