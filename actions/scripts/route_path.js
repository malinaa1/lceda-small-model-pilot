const a = __CLI__.args || {};
const net = a.net;
const width = Number(a.width || 10);
const layer = Number(a.layer || 1);
const points = a.points || [];

if (!net || !Array.isArray(points) || points.length < 2) {
  throw new Error("route_path 需要 net 与至少两个点的 points（单位 mil）");
}

const created = [];
for (let i = 0; i < points.length - 1; i++) {
  const [x1, y1] = points[i];
  const [x2, y2] = points[i + 1];
  if (Math.abs(x1 - x2) < 0.01 && Math.abs(y1 - y2) < 0.01) continue;
  const seg = await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, width, false);
  if (seg) created.push(seg.getState_PrimitiveId());
}

return {
  net,
  width,
  layer,
  segmentsCreated: created.length,
  primitiveIds: created,
  points,
};
