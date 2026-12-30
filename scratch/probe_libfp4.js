var out = {};
var lib = "86a0659a9e4d44cca9e0c584dc86041e";
var fp = "fa5603d882219520";
try { var g = await eda.lib_Footprint.get(fp, lib); out.get = g ? JSON.stringify(g).slice(0,600) : "null"; }
catch(e){ out.get = "ERR:"+e.message.slice(0,150); }
try { var geo = await eda.lib_Footprint.getGeometry(fp, lib); out.geo = geo ? JSON.stringify(geo).slice(0,1500) : "null"; }
catch(e){ out.geo = "ERR:"+e.message.slice(0,150); }
return JSON.stringify(out);
