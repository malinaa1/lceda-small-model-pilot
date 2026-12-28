const a = __CLI__.args || {};
const layer = a.layer;
const net = a.net;

const lines = await eda.pcb_PrimitiveLine.getAll(net, layer);

const items = [];
for (const l of lines) {
  items.push({
    primitiveId: l.getState_PrimitiveId(),
    net: l.getState_Net(),
    layer: l.getState_Layer(),
    lineWidth: l.getState_LineWidth(),
    startX: l.getState_StartX(),
    startY: l.getState_StartY(),
    endX: l.getState_EndX(),
    endY: l.getState_EndY(),
    locked: l.getState_PrimitiveLock(),
  });
}
return { count: items.length, items };
