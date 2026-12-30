var pours = await eda.pcb_PrimitivePour.getAll();
var poured = await eda.pcb_PrimitivePoured.getAll();
var info = { pours: pours ? pours.length : -1, poured: poured ? poured.length : -1 };
if (poured && poured.length) {
  var f = await poured[0].getState_PourFills();
  info.fills0 = Array.isArray(f) ? f.length : String(f);
  info.layer0 = poured[0].getState_Layer();
  info.net0 = poured[0].getState_Net();
}
return JSON.stringify(info);
