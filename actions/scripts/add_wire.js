const a = __CLI__.args || {};
const points = a.points || [];
const net = a.net;
const lineWidth = a.lineWidth == null ? null : Number(a.lineWidth);

if (!Array.isArray(points) || points.length < 2) {
  throw new Error("add_wire 需要至少两个点的 points 数组（原理图坐标单位 10mil）");
}

const flat = points.map((p) => {
  if (!Array.isArray(p) || p.length !== 2) throw new Error("points 每项必须是 [x, y]");
  return [Number(p[0]), Number(p[1])];
});

const segments = [];
for (let i = 0; i < flat.length - 1; i++) {
  const [x1, y1] = flat[i];
  const [x2, y2] = flat[i + 1];
  segments.push([x1, y1, x2, y2]);
}

const wire = await eda.sch_PrimitiveWire.create(segments, net, null, lineWidth, null);
if (!wire) throw new Error("原理图导线创建失败");
return {
  primitiveId: wire.getState_PrimitiveId(),
  net: wire.getState_Net(),
  lineWidth: wire.getState_LineWidth(),
};
