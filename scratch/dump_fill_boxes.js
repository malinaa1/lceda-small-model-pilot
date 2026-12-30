var pours = await eda.pcb_PrimitivePour.getAll();
var res = [];
for (var i = 0; i < pours.length; i++) {
  var p = pours[i];
  var reg = await p.getCopperRegion();
  var fills = await reg.getState_PourFills();
  var arr = Array.isArray(fills) ? fills : [];
  var boxes = [];
  for (var j = 0; j < arr.length; j++) {
    var cp = arr[j] && arr[j].path && arr[j].path.complexPolygon;
    if (!cp) { boxes.push(null); continue; }
    var minx = 1e9, miny = 1e9, maxx = -1e9, maxy = -1e9;
    for (var k = 0; k < cp.length; k++) {
      if (typeof cp[k] === 'number') continue;
      var x = cp[k][0], y = cp[k][1];
      if (typeof x !== 'number' || typeof y !== 'number') continue;
      if (x < minx) minx = x; if (x > maxx) maxx = x;
      if (y < miny) miny = y; if (y > maxy) maxy = y;
    }
    boxes.push([Math.round(minx*10)/10, Math.round(miny*10)/10, Math.round(maxx*10)/10, Math.round(maxy*10)/10]);
  }
  res.push({ layer: p.getState_Layer(), boxes: boxes });
}
return JSON.stringify(res);
