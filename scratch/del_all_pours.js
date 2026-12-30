const pours = await eda.pcb_PrimitivePour.getAll();
if (pours.length) await eda.pcb_PrimitivePour.delete(pours.map(p=>p.getState_PrimitiveId()));
const fills = await eda.pcb_PrimitivePoured.getAll();
if (fills.length) await eda.pcb_PrimitivePoured.delete(fills.map(p=>p.getState_PrimitiveId()));
await eda.pcb_Document.save();
return {pours: (await eda.pcb_PrimitivePour.getAll()).length, fills: (await eda.pcb_PrimitivePoured.getAll()).length};
