const a = __CLI__.args || {};
const net = a.net;

const vias = await eda.pcb_PrimitiveVia.getAll(net);

const items = [];
for (const v of vias) {
  items.push({
    primitiveId: v.getState_PrimitiveId(),
    net: v.getState_Net(),
    x: v.getState_X(),
    y: v.getState_Y(),
    diameter: v.getState_Diameter(),
    holeDiameter: v.getState_HoleDiameter(),
    viaType: v.getState_ViaType(),
    locked: v.getState_PrimitiveLock(),
  });
}
return { count: items.length, items };
