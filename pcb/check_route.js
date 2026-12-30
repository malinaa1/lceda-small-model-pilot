const a = __CLI__.args || {};
const out = {};

// 走线数量回读
const lines = await eda.pcb_PrimitiveLine.getAll();
const byNet = {};
for (const l of lines) {
  const n = l.getState_Net() || "(no net)";
  byNet[n] = (byNet[n] || 0) + 1;
}
out.trackCount = lines.length;
out.byNet = byNet;

// 直角/斜线统计：角度只能是 0/45/90/135
let rightAngle = 0;
let badAngle = 0;
for (const l of lines) {
  const dx = Math.abs(l.getState_EndX() - l.getState_StartX());
  const dy = Math.abs(l.getState_EndY() - l.getState_StartY());
  if (dx < 0.01 && dy < 0.01) continue;
  if (dx < 0.01 || dy < 0.01) rightAngle++;
  else if (Math.abs(dx - dy) > 0.5) badAngle++;
}
out.rightAngle = rightAngle;
out.badAngle = badAngle;

// DRC
try {
  const drc = await eda.pcb_Drc.check();
  out.drc = drc;
} catch (e) {
  out.drcError = String(e).slice(0, 200);
}
return out;
