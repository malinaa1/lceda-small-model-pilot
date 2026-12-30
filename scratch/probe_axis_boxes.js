// 在文档层(13)三个已知位置画 200x200mil 的小方块，用来实测画布的 y 方向与板框相对关系
const res = [];
const boxes = [
  ['A_left_top', 0, 0],
  ['B_left_bottom', 0, 1200],
  ['C_right_top', 3000, 0],
];
for (const [name, x, y] of boxes) {
  const pg = eda.pcb_MathPolygon.createPolygon(["R", x, y, x + 200, y + 200, 0, 0]);
  const pl = await eda.pcb_PrimitivePolyline.create("", 13, pg, 6, false);
  res.push({ name, id: pl.getState_PrimitiveId(), x, y });
}
return res;
