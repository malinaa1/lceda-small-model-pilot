var pours = await eda.pcb_PrimitivePour.getAll();
var out = [];
for (var i = 0; i < pours.length; i++) {
  var p = pours[i];
  var r = null, err = null;
  try { r = await p.getCopperRegion(); } catch (e) { err = String(e && e.message || e); }
  out.push({
    id: p.getState_PrimitiveId(), net: p.getState_Net(), layer: p.getState_Layer(),
    fillMethod: p.getState_PourFillMethod(), preserveSilos: p.getState_PreserveSilos(),
    priority: p.getState_PourPriority(), lineWidth: p.getState_LineWidth(),
    regionType: Object.prototype.toString.call(r), regionErr: err,
    regionKeys: r ? Object.keys(r).slice(0, 20).join(" | ") : null,
    regionProto: r ? Object.getOwnPropertyNames(Object.getPrototypeOf(r)).slice(0, 30).join(" | ") : null
  });
}
return JSON.stringify(out, null, 1);
