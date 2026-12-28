const a = __CLI__.args || {};
const x = Number(a.x);
const y = Number(a.y);
const width = Number(a.width);
const height = Number(a.height);
const lineWidth = Number(a.lineWidth || 5);

if (![x, y, width, height].every(Number.isFinite) || width <= 0 || height <= 0) {
  throw new Error("板框参数非法：需要 x/y/width/height，单位 mil");
}

const polygon = eda.pcb_MathPolygon.createPolygon(["R", x, y, width, height, 0, 0]);
if (!polygon) throw new Error("板框多边形创建失败");

const pl = await eda.pcb_PrimitivePolyline.create("", 11, polygon, lineWidth, false);
return {
  primitiveId: pl.getState_PrimitiveId(),
  layer: pl.getState_Layer(),
  lineWidth: pl.getState_LineWidth(),
  source: polygon.getSource(),
};
