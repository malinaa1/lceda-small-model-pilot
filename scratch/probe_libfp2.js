var out = {};
var lib = "86a0659a9e4d44cca9e0c584dc86041e";
var fp = "fa5603d882219520";
var tries = [
  ["v1", {libraryUuid: lib, uuid: fp}],
  ["v2", {libraryUuid: lib, footprintUuid: fp}],
  ["v3", fp]
];
for (var i=0;i<tries.length;i++){
  try { var r = await eda.lib_Footprint.get(tries[i][1]); out[tries[i][0]] = r ? JSON.stringify(r).slice(0,300) : "null"; }
  catch(e){ out[tries[i][0]] = "ERR:"+e.message.slice(0,120); }
}
return JSON.stringify(out);
