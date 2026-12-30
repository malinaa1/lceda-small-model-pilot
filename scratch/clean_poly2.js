const o = {};
const pls = await eda.pcb_PrimitivePolyline.getAll();
const kill = [];
for (const p of pls) {
  const poly = JSON.stringify(await p.getState_Polygon());
  if (poly.indexOf("245,1370") >= 0) kill.push(await p.getState_PrimitiveId());
}
o.kill = kill;
if (kill.length) await eda.pcb_PrimitivePolyline.delete(kill);
o.left = (await eda.pcb_PrimitivePolyline.getAll()).length;
await eda.pcb_Document.save();
return JSON.stringify(o);