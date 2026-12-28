const a = __CLI__.args || {};
const layer = a.layer;

const polylines = await eda.pcb_PrimitivePolyline.getAll();

const items = [];
for (const pl of polylines) {
  let source = null;
  try {
    source = pl.getState_Polygon()?.getSource?.() ?? null;
  } catch (e) {
    source = null;
  }
  items.push({
    primitiveId: pl.getState_PrimitiveId(),
    net: pl.getState_Net(),
    layer: pl.getState_Layer(),
    lineWidth: pl.getState_LineWidth(),
    locked: pl.getState_PrimitiveLock(),
    source,
  });
}
if (layer !== undefined) {
  return { count: items.filter((i) => i.layer === layer).length, items: items.filter((i) => i.layer === layer) };
}
return { count: items.length, items };
