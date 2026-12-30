const a = __CLI__.args || {};
const place = a.place || [];
// box_poly 优先：板框多边形的 R 参数是 [x, 顶边y, 宽, 高]（高度朝 -Y 长），
// 而 route.py/render.py 读的 box 是 [x0,y0,x1,y1] 常规两角点。两者必须分开给，否则
// 用同一个 box 会让布线器的板高变成 0（grid ny 变负数，整板布不通）。
const box = a.box_poly || a.box || null;
const res = { moved: [], missing: [] };

if (box && box.length === 4) {
  // box 的语义是 [x0, y0, x1, y1]。
  // 踩过的坑：EDA 的 "R" 多边形是**两个对角点** (x1,y1,x2,y2)，不是 (x,y,w,h)。
  // 以前把 w/h 传进去，等于给了第二个角 (3300, 1550)，实际板框变成 3300×3100，
  // 下面白空出一大块，器件全挤在框的上三分之一——这就是"板框跑到器件下面"的真相。
  const [x0, y0, x1, y1] = box.map(Number);
  const existing = await eda.pcb_PrimitivePolyline.getAll();
  const oldIds = existing.filter((pl) => pl.getState_Layer() === 11).map((pl) => pl.getState_PrimitiveId());
  // 顺序很关键：必须先建新框、再删旧框。反过来（先删到 0 个框再建）实测会抛
  // "Cannot read properties of undefined (reading 'primitiveId')"——板框层在
  // 完全没有轮廓时创建 primitive 会失败，于是板子变成没有板框。
  const polygon = eda.pcb_MathPolygon.createPolygon(["R", x0, y0, x1, y1, 0, 0]);
  const pl = await eda.pcb_PrimitivePolyline.create("", 11, polygon, 5, false);
  const newId = pl.getState_PrimitiveId();
  const dropped = oldIds.filter((id) => id !== newId);
  if (dropped.length) await eda.pcb_PrimitivePolyline.delete(dropped);
  res.outline = {
    replaced: dropped.length,
    id: newId,
    w: x1 - x0,
    h: y1 - y0,
    echo: pl.getState_Polygon().getSource(),
  };
}

const comps = await eda.pcb_PrimitiveComponent.getAll();
const byDes = {};
for (const c of comps) byDes[c.getState_Designator()] = c;

for (const row of place) {
  // row = [designator, x, y, rot] 或 [designator, x, y, rot, layer]
  // layer: 1=顶层(元件面) 2=底层。电池座这种大件放背面，把正面整个腾出来走线。
  const [des, x, y, rot, layer] = row;
  const c = byDes[des];
  if (!c) { res.missing.push(des); continue; }
  c.setState_X(Number(x));
  c.setState_Y(Number(y));
  if (rot !== undefined && rot !== null) c.setState_Rotation(Number(rot));
  if (layer !== undefined && layer !== null) c.setState_Layer(Number(layer));
  await c.done();
  res.moved.push({
    designator: des,
    x: c.getState_X(),
    y: c.getState_Y(),
    rotation: c.getState_Rotation(),
    layer: c.getState_Layer(),
  });
}
return res;
