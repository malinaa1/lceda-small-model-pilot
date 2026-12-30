// 取证：C3 的 GND 焊盘(667.4,-1080) 明明有线端压在上面，为什么 DRC 还说 No Connection？
// 直接问 EDA 自己：焊盘 net/layer/尺寸、贴在该点的每条线的 net/layer/宽度、以及 DRC 是否点名它。
const TARGET = { x: 667.4, y: -1080 };
const out = {};

const comps = await eda.pcb_PrimitiveComponent.getAll();
for (const c of comps) {
  for (const p of (await c.getAllPins()) || []) {
    if (Math.hypot(p.getState_X() - TARGET.x, p.getState_Y() - TARGET.y) < 1.5) {
      out.pad = {
        ref: c.getState_Designator(),
        id: p.primitiveId,
        net: p.getState_Net(),
        layer: p.getState_Layer(),
        num: p.getState_PadNumber && p.getState_PadNumber(),
        pad: (function () { try { return p.getState_Pad(); } catch (e) { return String(e.message); } })(),
        hole: (function () { try { return p.getState_Hole(); } catch (e) { return String(e.message); } })(),
      };
    }
  }
}

const lines = await eda.pcb_PrimitiveLine.getAll();
out.near = [];
for (const l of lines) {
  const d = Math.min(
    Math.hypot(l.getState_StartX() - TARGET.x, l.getState_StartY() - TARGET.y),
    Math.hypot(l.getState_EndX() - TARGET.x, l.getState_EndY() - TARGET.y));
  if (d < 2) {
    out.near.push({
      net: l.getState_Net(), layer: l.getState_Layer(), w: l.getState_LineWidth(),
      x1: l.getState_StartX(), y1: l.getState_StartY(), x2: l.getState_EndX(), y2: l.getState_EndY(),
    });
  }
}

const r = await eda.pcb_Drc.checkDetailed();
let obj = r; if (typeof r === "string") obj = JSON.parse(r);
const vs = (obj && obj.violations) || [];
out.drc = { total: obj && obj.totalCount, hit: vs.filter((v) => v.obj1 === out.pad?.id).map((v) => ({ rule: v.ruleName, et: v.errorType, t: v.obj1Type, x: v.position && v.position.x, y: v.position && v.position.y })) };
return out;
