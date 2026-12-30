const del = [];
for (const p of await eda.pcb_PrimitivePour.getAll()) del.push(await p.getState_PrimitiveId());
if (del.length) await eda.pcb_PrimitivePour.delete(del);
let n = (await eda.pcb_PrimitivePour.getAll()).length;
let m = (await eda.pcb_PrimitivePoured.getAll()).length;
await eda.pcb_Document.save();
return JSON.stringify({ deleted: del.length, pours: n, poured: m });