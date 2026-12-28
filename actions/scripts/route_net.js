const a = __CLI__.args || {};
const net = a.net_name;
const width = Number(a.width || 10);
const layer = Number(a.layer || 1);

if (!net || !Number.isFinite(width) || width <= 0) {
  throw new Error("route_net 需要 net_name，width 必须大于 0，单位 mil");
}

const comps = await eda.pcb_PrimitiveComponent.getAll();
const anchors = [];
for (const c of comps) {
  const pins = await c.getAllPins();
  for (const p of pins || []) {
    if (p.getState_Net() === net) {
      anchors.push({ x: p.getState_X(), y: p.getState_Y() });
    }
  }
}

if (anchors.length < 2) {
  return { net, routed: false, reason: `网络 ${net} 的焊盘锚点不足 2 个（实际 ${anchors.length}）。` };
}

anchors.sort((p, q) => (p.x - q.x) || (p.y - q.y));
const created = [];
for (let i = 0; i < anchors.length - 1; i++) {
  const p = anchors[i];
  const q = anchors[i + 1];
  if (Math.abs(p.x - q.x) > 0.01) {
    const seg = await eda.pcb_PrimitiveLine.create(net, layer, p.x, p.y, q.x, p.y, width, false);
    if (seg) created.push(seg.getState_PrimitiveId());
  }
  if (Math.abs(p.y - q.y) > 0.01) {
    const seg = await eda.pcb_PrimitiveLine.create(net, layer, q.x, p.y, q.x, q.y, width, false);
    if (seg) created.push(seg.getState_PrimitiveId());
  }
}

return {
  net,
  routed: true,
  anchors: anchors.length,
  segmentsCreated: created.length,
  primitiveIds: created,
  width,
  layer,
};
