var s = await eda.lib_Footprint.getDocumentSource("fa5603d882219520","86a0659a9e4d44cca9e0c584dc86041e");
var s2 = s.replace(/\r?\n/g, "");
var chunks = s2.split("|");
var out = { kinds: {}, prims: [] };
for (var i=0;i<chunks.length;i++){
  var d = null;
  try { d = JSON.parse(chunks[i]); } catch(e){ continue; }
  var t = d.type;
  out.kinds[t] = (out.kinds[t]||0)+1;
  if (t && t !== "LAYER" && t !== "DOCHEAD" && t !== "META") out.prims.push(JSON.stringify(d));
}
return JSON.stringify(out);
