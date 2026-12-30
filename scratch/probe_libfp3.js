var out = {};
var comps = await eda.pcb_PrimitiveComponent.getAll();
var c = null;
for (var i=0;i<comps.length;i++){ if (comps[i].getState_Designator() === "BT1") c = comps[i]; }
out.compMethods = Object.getOwnPropertyNames(Object.getPrototypeOf(c)).join(" | ");
out.fpGetLen = eda.lib_Footprint.get.length;
out.fpGeoLen = eda.lib_Footprint.getGeometry.length;
out.fpGetSrc = String(eda.lib_Footprint.get).slice(0,200);
out.fpGeoSrc = String(eda.lib_Footprint.getGeometry).slice(0,200);
return JSON.stringify(out);
