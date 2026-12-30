// 收尾：删测试方块、板框按"中心点"语义重新定位到覆盖器件的区间
// 已知：R 的 (x,y) 是矩形中心（DRC 报的铜区坐标恒比参数低 h/2）
// 器件区：x 118..3375、y 90..1160 → 中心取 (1747, 625)，尺寸 3450x1350
const lines = await eda.pcb_PrimitivePolyline.getAll();
const kill = lines.filter((p) => p.getState_Layer() === 13).map((p) => p.getState_PrimitiveId());
if (kill.length) await eda.pcb_PrimitivePolyline.delete(kill);

const oldIds = lines.filter((p) => p.getState_Layer() === 11).map((p) => p.getState_PrimitiveId());
const pg = eda.pcb_MathPolygon.createPolygon(['R', 1747, 625, 3450, 1350, 0, 0]);
const pl = await eda.pcb_PrimitivePolyline.create('', 11, pg, 5, false);
const newId = pl.getState_PrimitiveId();
const dropped = oldIds.filter((id) => id !== newId);
if (dropped.length) await eda.pcb_PrimitivePolyline.delete(dropped);

// 铜皮同步：中心 (1747,625)，内缩 24mil（0.6mm）
const pours = await eda.pcb_PrimitivePour.getAll();
if (pours.length) await eda.pcb_PrimitivePour.delete(pours.map((p) => p.getState_PrimitiveId()));
const made = [];
for (const [layer, name] of [[1, 'GND_TOP'], [2, 'GND_BOT']]) {
  const poly = eda.pcb_MathPolygon.createPolygon(['R', 1747, 625, 3402, 1302, 0, 0]);
  const p = await eda.pcb_PrimitivePour.create('GND', layer, poly, undefined, true, name, 0, 8);
  await p.rebuildCopperRegion();
  made.push({ layer, id: p.getState_PrimitiveId(), name });
}
await eda.pcb_Document.save();
return { killedSquares: kill.length, outline: { id: newId, src: pl.getState_Polygon().getSource() }, pours: made };
