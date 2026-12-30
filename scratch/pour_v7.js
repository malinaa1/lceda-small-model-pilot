var pours = await eda.pcb_PrimitivePour.getAll();
if (pours.length) await eda.pcb_PrimitivePour.delete(pours.map(function(p){return p.getState_PrimitiveId();}));
var made = [];
for (const pair of [[1,'GND_TOP'],[2,'GND_BOT']]) {
  var poly = eda.pcb_MathPolygon.createPolygon(['R', 265, 1080, 2920, 810, 0, 0]);
  var p = await eda.pcb_PrimitivePour.create('GND', pair[0], poly, 'solid', false, pair[1], 0, 0.2);
  var reg = await p.getCopperRegion();
  var conv = null;
  if (!reg) { try { conv = await p.convertToFill(); } catch (e) { conv = "ERR:" + (e && e.message); } }
  made.push({layer: pair[0], id: p.getState_PrimitiveId(), region: !!reg, conv: conv === null ? "skip" : String(conv).slice(0, 120)});
}
await eda.pcb_Document.save();
var poured = await eda.pcb_PrimitivePoured.getAll();
return JSON.stringify({made: made, pouredCount: poured ? poured.length : -1});
