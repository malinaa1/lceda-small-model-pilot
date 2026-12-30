var s = await eda.lib_Footprint.getDocumentSource("fa5603d882219520","86a0659a9e4d44cca9e0c584dc86041e");
var chunks = s.replace(/\r?\n/g, "").split("|");
var bb = {}; var samp = "";
function add(layer, x, y){
  var b = bb[layer] || (bb[layer] = {x0:1e9,y0:1e9,x1:-1e9,y1:-1e9,n:0});
  if (x<b.x0) b.x0=x; if (y<b.y0) b.y0=y; if (x>b.x1) b.x1=x; if (y>b.y1) b.y1=y; b.n++;
}
for (var i=0;i<chunks.length;i++){
  var d = null;
  try { d = JSON.parse(chunks[i]); } catch(e){ continue; }
  if (d && d.path && d.layerId !== undefined){
    if (!samp) samp = JSON.stringify(d.path).slice(0,160) + " @L" + d.layerId;
    var p = d.path;
    for (var j=0;j<p.length;j++){
      if (Array.isArray(p[j])) {
        var nm = String(p[j][0]);
        if ((nm === "L" || nm === "M" || nm === "P") && p[j].length >= 3 && typeof p[j][1] === "number") add(d.layerId, p[j][1], p[j][2]);
        else if (nm === "A" && p[j].length >= 6 && typeof p[j][5] === "number") add(d.layerId, p[j][5], p[j][6]);
      } else if (p[j] && typeof p[j].x === "number") add(d.layerId, p[j].x, p[j].y);
    }
  }
}
return JSON.stringify({bb: bb, samp: samp});
