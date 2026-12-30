const o = { list: [] };
const pls = await eda.pcb_PrimitivePolyline.getAll();
const kill = [];
for (const p of pls) {
  const layer = await p.getState_Layer();
  const poly = await p.getState_Polygon();
  const item = { layer: layer, poly: JSON.stringify(poly).slice(0, 160) };
  o.list.push(item);
  if (layer !== 11) kill.push(await p.getState_PrimitiveId());
}
o.kill = kill;
if (kill.length) await eda.pcb_PrimitivePolyline.delete(kill);
o.left = (await eda.pcb_PrimitivePolyline.getAll()).length;
await eda.pcb_Document.save();
return JSON.stringify(o).slice(0, 900);