const del = [];
for (const p of await eda.pcb_PrimitivePour.getAll()) del.push(await p.getState_PrimitiveId());
if (del.length) await eda.pcb_PrimitivePour.delete(del);
await eda.pcb_Document.save();
return JSON.stringify({ deleted: del.length, left: (await eda.pcb_PrimitivePour.getAll()).length });
