var s = await eda.lib_Footprint.getDocumentSource("fa5603d882219520","86a0659a9e4d44cca9e0c584dc86041e");
var chunks = s.replace(/\r?\n/g, "").split("|");
var keys = {};
var sample = "";
for (var i=0;i<chunks.length;i++){
  var d = null;
  try { d = JSON.parse(chunks[i]); } catch(e){ continue; }
  if (!d.type) {
    var k = Object.keys(d).sort().join(",");
    keys[k] = (keys[k]||0)+1;
    if (!sample) sample = JSON.stringify(d).slice(0, 300);
  }
}
return JSON.stringify({keys: keys, sample: sample});
