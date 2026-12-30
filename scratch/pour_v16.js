const o = {};
const del = [];
for (const p of await eda.pcb_PrimitivePour.getAll()) del.push(await p.getState_PrimitiveId());
if (del.length) await eda.pcb_PrimitivePour.delete(del);
// 板 171.4..3290.4 / -146.5..1496.5 ; 内缩 50mil
const poly = eda.pcb_MathPolygon.createPolygon(['R', 221.4, 1446.5, 3019, 1543, 0, 0]);
const t = await eda.pcb_PrimitivePour.create('GND', 1, poly, 'solid', false, 'GND_TOP', 1, 0.2, false);
const b = await eda.pcb_PrimitivePour.create('GND', 2, poly, 'solid', false, 'GND_BOT', 1, 0.2, false);
o.polys = [JSON.stringify(await t.getState_ComplexPolygon()), JSON.stringify(await b.getState_ComplexPolygon())];
await eda.pcb_Document.save();
return JSON.stringify(o).slice(0, 600);