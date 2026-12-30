var pours = await eda.pcb_PrimitivePour.getAll();
var out = [];
for (var i = 0; i < pours.length; i++) {
  var p = pours[i];
  var reg = await p.getCopperRegion();
  var fills = await reg.getState_PourFills();
  var arr = Array.isArray(fills) ? fills : ((fills && fills.data) || []);
  var shapes = arr.map(function (f) {
    if (Array.isArray(f)) return { kind: "arr", n: f.length, sample: f.slice(0, 2) };
    return { kind: typeof f, keys: Object.keys(f).join(" | "), raw: JSON.stringify(f).slice(0, 240) };
  });
  out.push({ layer: p.getState_Layer(), n: arr.length, shapes: shapes });
}
return JSON.stringify(out, null, 1);
