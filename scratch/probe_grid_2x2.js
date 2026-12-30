// 用 2x2 已知方格测真实坐标映射：A(0,0) B(1000,0) C(0,1000) D(1000,1000)，每格 200x200
const spots = [['A', 0, 0], ['B', 1000, 0], ['C', 0, 1000], ['D', 1000, 1000]];
const made = [];
for (const [name, x, y] of spots) {
  const pg = eda.pcb_MathPolygon.createPolygon(['R', x, y, 200, 200, 0, 0]);
  const pl = await eda.pcb_PrimitivePolyline.create('', 13, pg, 8, false);
  made.push({ name, x, y, id: pl.getState_PrimitiveId() });
}
return made;
