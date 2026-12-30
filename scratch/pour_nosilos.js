var pours = await eda.pcb_PrimitivePour.getAll();
var out = [];
for (var i = 0; i < pours.length; i++) {
  var p = pours[i];
  var reg0 = await p.getCopperRegion();
  var f0 = await reg0.getState_PourFills();
  var before = Array.isArray(f0) ? f0.length : 0;
  await p.setState_PreserveSilos(false);
  await p.rebuildCopperRegion();
  var reg1 = await p.getCopperRegion();
  var f1 = await reg1.getState_PourFills();
  var after = Array.isArray(f1) ? f1.length : 0;
  out.push({ layer: p.getState_Layer(), net: p.getState_Net(), silos: p.getState_PreserveSilos(), fillsBefore: before, fillsAfter: after });
}
await eda.pcb_Document.save();
return JSON.stringify(out, null, 1);
