const all = await eda.pcb_PrimitivePour.getAll();
const info = all.map((p) => {
  let copper = false;
  try { copper = !!p.getCopperRegion(); } catch (e) { copper = false; }
  return {
    id: p.getState_PrimitiveId(), net: p.getState_Net(), layer: p.getState_Layer(),
    name: p.getState_PourName(), method: p.getState_PourFillMethod(),
    priority: p.getState_PourPriority(), copper,
  };
});
let save = null;
try { save = await eda.pcb_Document.save(); } catch (e) { save = 'ERR:' + String(e).slice(0, 140); }
return { total: all.length, info, save };
