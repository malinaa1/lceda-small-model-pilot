var comps = await eda.pcb_PrimitiveComponent.getAll();
var bt = null;
for (var i = 0; i < comps.length; i++) { if (comps[i].getState_Designator() === 'BT1') bt = comps[i]; }
if (!bt) return "no BT1";
var names = Object.getOwnPropertyNames(Object.getPrototypeOf(bt)).filter(function(n){ return /BBox|Bound|Size|Outline|Extent/i.test(n); });
var out = { methods: names.join(" | ") };
if (bt.getState_BBox) { try { out.bbox = await bt.getState_BBox(); } catch (e) { out.bboxErr = String(e && e.message); } }
return JSON.stringify(out);
