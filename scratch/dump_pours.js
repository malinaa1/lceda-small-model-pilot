const ps = await eda.pcb_PrimitivePour.getAll();
const out = [];
for (const p of ps) {
  const o = {};
  o.id = await p.getState_PrimitiveId();
  o.net = await p.getState_Net();
  o.layer = await p.getState_Layer();
  o.name = await p.getState_PourName();
  o.method = await p.getState_PourFillMethod();
  o.prio = await p.getState_PourPriority();
  o.silos = await p.getState_PreserveSilos();
  o.lw = await p.getState_LineWidth();
  o.poly = JSON.stringify(await p.getState_ComplexPolygon());
  out.push(o);
}
return JSON.stringify(out).slice(0, 3500);