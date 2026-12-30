var out = {};
var comps = await eda.pcb_PrimitiveComponent.getAll();
for (var i=0;i<comps.length;i++){
  var d = comps[i].getState_Designator ? comps[i].getState_Designator() : null;
  if (d === "BT1") { out.bt1 = JSON.stringify(comps[i]); }
}
var classes = ["pcb_PrimitiveArc","pcb_PrimitiveFill","pcb_PrimitiveLine","pcb_PrimitiveObject","pcb_PrimitiveRegion","pcb_PrimitiveString"];
out.counts = {};
for (var c=0;c<classes.length;c++){
  try { var a = await eda[classes[c]].getAll(); out.counts[classes[c]] = a ? a.length : -1; }
  catch(e){ out.counts[classes[c]] = "ERR:"+e.message; }
}
try {
  var objs = await eda.pcb_PrimitiveObject.getAll();
  if (objs && objs.length){ out.objKeys = Object.keys(objs[0]).join(" | "); out.objState0 = JSON.stringify(objs[0]); }
} catch(e){ out.objErr = e.message; }
return JSON.stringify(out);
