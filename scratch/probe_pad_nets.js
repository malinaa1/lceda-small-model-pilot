// 查 DRC 报未连接的那几个焊盘，到底挂的是哪个网络
const targets = [[420, 234], [524, 250], [2527, 470], [2400, 425], [2272, 370], [1670, 260], [1775, 364], [1951, 490]];
const pads = await eda.pcb_PrimitivePad.getAll();
const rows = [];
for (const p of pads) {
  const x = p.getState_X ? p.getState_X() : null;
  const y = p.getState_Y ? p.getState_Y() : null;
  if (x === null || y === null) continue;
  for (const [tx, ty] of targets) {
    if (Math.abs(x - tx) < 25 && Math.abs(y - ty) < 25) {
      rows.push({
        x: Math.round(x), y: Math.round(y),
        net: p.getState_Net ? p.getState_Net() : '?',
        layer: p.getState_Layer ? p.getState_Layer() : '?',
        hole: p.getState_HoleDiameter ? p.getState_HoleDiameter() : null,
      });
      break;
    }
  }
}
// 顺便统计全板焊盘挂了几种网络
const nets = {};
for (const p of pads) {
  const n = p.getState_Net ? p.getState_Net() : '(null)';
  nets[n] = (nets[n] || 0) + 1;
}
return { padTotal: pads.length, matched: rows, netHistogram: nets };
