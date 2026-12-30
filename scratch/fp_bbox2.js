var s = await eda.lib_Footprint.getDocumentSource("fa5603d882219520","86a0659a9e4d44cca9e0c584dc86041e");
var chunks = s.replace(/\r?\n/g, "").split("|");
var bb = {}; var cmds = {};
for (var i=0;i<chunks.length;i++){
  var d = null;
  try { d = JSON.parse(chunks[i]); } catch(e){ continue; }
  if (d && d.path && d.layerId !== undefined){
    var b = bb[d.layerId] || (bb[d.layerId] = {x0:1e9,y0:1e9,x1:-1e9,y1:-1e9,n:0});
    var p = d.path;
    for (var j=0;j<p.length;j++){
      var seg = p[j]; if (!Array.isArray(seg)) continue;
      var nm = String(seg[0]); cmds[nm] = (cmds[nm]||0)+1;
      var nums = [];
      for (var k=1;k<seg.length;k++) if (typeof seg[k] === "number") nums.push(seg[k]);
      if (nm === "CIRCLE" && nums.length >= 3){
        var cx=nums[0], cy=nums[1], r=nums[2];
        if (cx-r<b.x0)b.x0=cx-r; if (cy-r<b.y0)b.y0=cy-r; if (cx+r>b.x1)b.x1=cx+r; if (cy+r>b.y1)b.y1=cy+r; b.n++;
      } else {
        for (var q=0;q+1<nums.length;q+=2){
          var x=nums[q], y=nums[q+1];
          if (x<b.x0)b.x0=x; if (y<b.y0)b.y0=y; if (x>b.x1)b.x1=x; if (y>b.y1)b.y1=y; b.n++;
        }
      }
    }
  }
}
return JSON.stringify({bb: bb, cmds: cmds});
