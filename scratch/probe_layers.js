var regs = await eda.pcb_PrimitiveRegion.getAll();
var pl = await eda.pcb_PrimitivePolyline.getAll();
var lines = await eda.pcb_PrimitiveLine.getAll();
function bboxOf(list, getter){
  var b = null;
  for (var i=0;i<list.length;i++){
    var s = list[i][getter]();
    if (!s || !s.length) continue;
    for (var j=0;j<s.length;j++){
      var seg = s[j];
      if (!Array.isArray(seg)) continue;
      var nums = seg.filter(function(v){ return typeof v === "number"; });
      for (var q=0;q+1<nums.length;q+=2){
        var x=nums[q], y=nums[q+1];
        if (!b) b = {x0:x,y0:y,x1:x,y1:y};
        if (x<b.x0)b.x0=x; if (y<b.y0)b.y0=y; if (x>b.x1)b.x1=x; if (y>b.y1)b.y1=y;
      }
    }
  }
  return b;
}
return JSON.stringify({regions: regs ? regs.length : -1, polylines: pl.length, lines: lines.length});
