const o = {};
const poly = eda.pcb_MathPolygon.createPolygon(['R', 196.4, 1471.5, 3069, 1593, 0, 0]);
const t = await eda.pcb_PrimitivePour.create('GND', 1, poly, 'solid', false, 'GND_TOP', 1, 0.2, false);
const b = await eda.pcb_PrimitivePour.create('GND', 2, poly, 'solid', false, 'GND_BOT', 1, 0.2, false);
o.created = [!!t, !!b];
for (const p of await eda.pcb_PrimitivePour.getAll()) {
  o.pushes = o.pushes || [];
  o.pushes.push({ n: await p.getState_PourName(), prio: await p.getState_PourPriority(), layer: await p.getState_Layer(), net: await p.getState_Net() });
}
await eda.pcb_Document.save();
return JSON.stringify(o).slice(0, 800);