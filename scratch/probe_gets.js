var kinds = ["pcb_PrimitiveComponent","pcb_PrimitiveLine","pcb_PrimitivePad","pcb_PrimitiveVia","pcb_PrimitivePolyline","pcb_PrimitivePour","pcb_PrimitivePoured"];
var out = [];
for (var i = 0; i < kinds.length; i++) {
  var k = kinds[i];
  var st = "ok";
  try { var r = await eda[k].getAll(); st = r === null ? "NULL" : (Array.isArray(r) ? "len" + r.length : typeof r); }
  catch (e) { st = "ERR:" + (e && e.message); }
  out.push(k + " -> " + st);
}
return out.join("\n");
