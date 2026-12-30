var log = [];
var test = async function(name, poly, args) {
  var p = await eda.pcb_PrimitivePour.create.apply(null, ['GND', 1, poly].concat(args));
  if (p && p.done) { try { await p.done(); } catch (e) {} }
  var r = p ? await p.getCopperRegion() : null;
  var afterDone = r ? "region" : "none";
  if (p) { try { await p.rebuildCopperRegion(); } catch (e) { log.push(name + " rebuildERR " + (e && e.message)); } }
  var all = await eda.pcb_PrimitivePour.getAll();
  var r2 = p ? await p.getCopperRegion() : null;
  var f = r2 ? await r2.getState_PourFills() : null;
  log.push(name + " before=" + afterDone + " after=" + (r2 ? "region" : "none") + " fills=" + (Array.isArray(f) ? f.length : String(f)) + " id=" + (p ? p.getState_PrimitiveId() : "-"));
  if (p) await eda.pcb_PrimitivePour.delete([p.getState_PrimitiveId()]);
};
var polyA = eda.pcb_MathPolygon.createPolygon(['R', 265, 1080, 2920, 810, 0, 0]);
await test("A_solid_nosilos", polyA, ['solid', false, 'T1', 0, 0.2]);
var polyB = eda.pcb_MathPolygon.createPolygon(['R', 265, 1080, 2920, 810, 0, 0]);
await test("B_default", polyB, [undefined, true, 'T2', 0]);
await eda.pcb_Document.save();
return JSON.stringify(log);
