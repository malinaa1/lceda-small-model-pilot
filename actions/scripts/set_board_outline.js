const a = __CLI__.args || {};
const x = Number(a.x);
const y = Number(a.y);
const width = Number(a.width);
const height = Number(a.height);
const lineWidth = Number(a.lineWidth || 5);

if (![x, y, width, height].every(Number.isFinite) || width <= 0 || height <= 0) {
  throw new Error("板框参数非法：需要 x/y/width/height，单位 mil");
}

// 板框是"设置"语义：先删掉 Outline 层已有的折线，再画新的，避免叠出两个矩形
const existing = await eda.pcb_PrimitivePolyline.getAll();
const oldIds = existing
  .filter((pl) => pl.getState_Layer() === 11)
  .map((pl) => pl.getState_PrimitiveId());
if (oldIds.length) {
  await eda.pcb_PrimitivePolyline.delete(oldIds);
}

const polygon = eda.pcb_MathPolygon.createPolygon(["R", x, y, width, height, 0, 0]);
if (!polygon) throw new Error("板框多边形创建失败");

const pl = await eda.pcb_PrimitivePolyline.create("", 11, polygon, lineWidth, false);
return {
  primitiveId: pl.getState_PrimitiveId(),
  replacedOldOutlines: oldIds.length,
  layer: pl.getState_Layer(),
  lineWidth: pl.getState_LineWidth(),
  source: polygon.getSource(),
};
