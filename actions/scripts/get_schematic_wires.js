const wires = await eda.sch_PrimitiveWire.getAll();
const items = [];
for (const w of wires || []) {
  items.push({
    primitiveId: w.getState_PrimitiveId(),
    net: w.getState_Net(),
    line: w.getState_Line ? w.getState_Line() : null,
    lineWidth: w.getState_LineWidth ? w.getState_LineWidth() : null,
  });
}
return { count: items.length, items };
