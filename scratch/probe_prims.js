var keys = Object.keys(eda).filter(function(k){ return /^pcb_Primitive/.test(k); });
var out = { kinds: keys.join(" | ") };
var pl = await eda.pcb_PrimitivePolyline.getAll();
out.polyCount = pl ? pl.length : -1;
if (pl && pl.length) {
  var byLayer = {};
  for (var i = 0; i < pl.length; i++) { var L = pl[i].getState_Layer(); byLayer[L] = (byLayer[L] || 0) + 1; }
  out.polyByLayer = JSON.stringify(byLayer);
  out.polyStateKeys = Object.keys(pl[0]).join(" | ");
  var proto = Object.getOwnPropertyNames(Object.getPrototypeOf(pl[0])).filter(function(n){return n.indexOf("getState")===0;}).join(" | ");
  out.polyGetters = proto;
}
return JSON.stringify(out);
