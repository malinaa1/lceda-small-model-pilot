// 用"板框自己的复杂多边形"直接作为铺铜轮廓：几何与板框严格一致，不依赖 R 参数语义
const lines = await eda.pcb_PrimitivePolyline.getAll();
const outline = lines.find((p) => p.getState_Layer() === 11);
if (!outline) return { err: 'no outline' };

const pg = outline.getState_Polygon();
let bbox = null;
try { bbox = pg.getBoundingBox ? pg.getBoundingBox() : (pg.getState_BoundingBox ? pg.getState_BoundingBox() : null); } catch (e) { bbox = 'err:' + String(e).slice(0, 80); }

// 删旧铜，按板框多边形重建正反两块
const oldPours = await eda.pcb_PrimitivePour.getAll();
if (oldPours.length) await eda.pcb_PrimitivePour.delete(oldPours.map((p) => p.getState_PrimitiveId()));

const made = [];
const errors = [];
for (const [layer, pourName] of [[1, 'GND_TOP'], [2, 'GND_BOT']]) {
  try {
    const p = await eda.pcb_PrimitivePour.create('GND', layer, pg, undefined, true, pourName, 0, 8);
    let rebuild = 'void';
    try { const r = await p.rebuildCopperRegion(); rebuild = r === undefined ? 'void' : (r ? 'ok' : 'null'); }
    catch (e) { errors.push({ layer, step: 'rebuild', msg: String(e).slice(0, 160) }); }
    made.push({ layer, id: p.getState_PrimitiveId(), pourName, rebuild });
  } catch (e) {
    errors.push({ layer, step: 'create', msg: String(e).slice(0, 160) });
  }
}
await eda.pcb_Document.save();
return { bbox, made, errors };
