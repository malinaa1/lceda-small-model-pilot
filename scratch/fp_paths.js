var s = await eda.lib_Footprint.getDocumentSource("fa5603d882219520","86a0659a9e4d44cca9e0c584dc86041e");
var chunks = s.replace(/\r?\n/g, "").split("|");
var out = [];
for (var i=0;i<chunks.length;i++){
  var d = null;
  try { d = JSON.parse(chunks[i]); } catch(e){ continue; }
  if (d && d.path) {
    out.push("L" + d.layerId + " w=" + d.width + " :: " + JSON.stringify(d.path).slice(0,110));
  }
}
return JSON.stringify(out);
