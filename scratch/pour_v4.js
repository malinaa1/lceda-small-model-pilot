var pours = await eda.pcb_PrimitivePour.getAll();
var log = [];
for (var i = 0; i < pours.length; i++) {
  var p = pours[i];
  var before = await p.getCopperRegion();
  var bf = before ? await before.getState_PourFills() : "no-region";
  if (before) await p.rebuildCopperRegion();
  var after = await p.getCopperRegion();
  var af = after ? await after.getState_PourFills() : "no-region";
  log.push({
    layer: p.getState_Layer(),
    fillsBefore: Array.isArray(bf) ? bf.length : String(bf),
    fillsAfter: Array.isArray(af) ? af.length : String(af),
    fillMethod: p.getState_PourFillMethod(),
    lineWidth: p.getState_LineWidth(),
    polySource: String(JSON.stringify(p.getState_ComplexPolygon ? p.getState_ComplexPolygon() : null)).slice(0, 120)
  });
}
await eda.pcb_Document.save();
return JSON.stringify(log);
