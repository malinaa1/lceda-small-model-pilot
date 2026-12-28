const a = __CLI__.args || {};
const layer = a.layer;
const locked = typeof a.locked === "boolean" ? a.locked : undefined;

const comps = layer === undefined
  ? await eda.pcb_PrimitiveComponent.getAll()
  : await eda.pcb_PrimitiveComponent.getAll(layer, locked);

const items = [];
for (const c of comps) {
  let pins = [];
  try {
    const allPins = await c.getAllPins();
    pins = (allPins || []).map((p) => ({
      primitiveId: p.getState_PrimitiveId(),
      padNumber: p.getState_PadNumber(),
      net: p.getState_Net(),
      x: p.getState_X(),
      y: p.getState_Y(),
      rotation: p.getState_Rotation(),
      parentId: p.getState_ParentComponentPrimitiveId(),
    }));
  } catch (e) {
    pins = [];
  }
  items.push({
    primitiveId: c.getState_PrimitiveId(),
    designator: c.getState_Designator(),
    name: c.getState_Name(),
    footprint: c.getState_Footprint ? c.getState_Footprint() : null,
    x: c.getState_X(),
    y: c.getState_Y(),
    rotation: c.getState_Rotation(),
    layer: c.getState_Layer(),
    locked: c.getState_PrimitiveLock(),
    addIntoBom: c.getState_AddIntoBom(),
    supplierId: c.getState_SupplierId(),
    manufacturerId: c.getState_ManufacturerId(),
    pads: pins,
  });
}
return { count: items.length, items };
