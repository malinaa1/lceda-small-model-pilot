var out = {};
var fp = "fa5603d882219520";
var libs = ["a1714225d15e4b45a9fc58edd98c0741","86a0659a9e4d44cca9e0c584dc86041e"];
for (var i=0;i<libs.length;i++){
  try { var s = await eda.lib_Footprint.getDocumentSource(fp, libs[i]); out["src_"+i] = s ? String(typeof s === "string" ? s : JSON.stringify(s)).slice(0,400) : "null"; }
  catch(e){ out["src_"+i] = "ERR:"+e.message.slice(0,120); }
  try { var g = await eda.lib_Footprint.getGeometry(fp, libs[i]); out["geo_"+i] = g ? JSON.stringify(g).slice(0,800) : "null"; }
  catch(e){ out["geo_"+i] = "ERR:"+e.message.slice(0,120); }
}
return JSON.stringify(out);
