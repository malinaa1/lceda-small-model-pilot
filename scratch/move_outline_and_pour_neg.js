// 修正坐标系：EDA 里器件落在 y 负区间（屏幕向上），板框/铜皮必须同样放负区间
// 板框 = R(x, y, w, h) 语义 → R(0, -1350, 3450, 1350) 覆盖 y=-1350..0
const OLD = await eda.pcb_PrimitivePolyline.getAll();
const oldOutlines = OLD.filter((p) => p.getState_Layer() === 11).map((p) => p.getState_PrimitiveId());

// 先建新框（板框层为 0 个轮廓时创建会抛错，故先建后删）
const pgOutline = eda.pcb_MathPolygon.createPolygon(['R', 0, -1350, 3450, 1350, 0, 0]);
const plOutline = await eda.pcb_PrimitivePolyline.create('', 11, pgOutline, 5, false);
const newOutlineId = plOutline.getState_PrimitiveId();
const dropOutlines = oldOutlines.filter((id) => id !== newOutlineId);
if (dropOutlines.length) await eda.pcb_PrimitivePolyline.delete(dropOutlines);

// 铜皮：删旧重建，同样移到负区间，内缩 12mil
const oldPours = await eda.pcb_PrimitivePour.getAll();
if (oldPours.length) await eda.pcb_PrimitivePour.delete(oldPours.map((p) => p.getState_PrimitiveId()));

const made = [];
const errors = [];
for (const [layer, pourName] of [[1, 'GND_TOP'], [2, 'GND_BOT']]) {
  try {
    const poly = eda.pcb_MathPolygon.createPolygon(['R', 12, -1338, 3426, 1326, 0, 0]);
    const p = await eda.pcb_PrimitivePour.create('GND', layer, poly, undefined, true, pourName, 0, 8);
    let rebuild = 'void';
    try { const r = await p.rebuildCopperRegion(); rebuild = r === undefined ? 'void' : (r ? 'ok' : 'null'); }
    catch (e) { errors.push({ layer, step: 'rebuild', msg: String(e).slice(0, 160) }); }
    made.push({ layer, id: p.getState_PrimitiveId(), pourName, rebuild });
  } catch (e) {
    errors.push({ layer, step: 'create', msg: String(e).slice(0, 160) });
  }
}

await eda.pcb_Document.save();
return { outline: { id: newOutlineId, src: plOutline.getState_Polygon().getSource(), droppedOld: dropOutlines.length }, pours: made, deletedOldPours: oldPours.length, errors };
