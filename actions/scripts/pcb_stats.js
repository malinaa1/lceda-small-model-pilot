const safe = async function(fn) {
  try { const r = await fn(); return Array.isArray(r) ? r : (r && Array.isArray(r.items) ? r.items : []); }
  catch (e) { return []; }
};
const lines = await safe(function(){ return eda.pcb_PrimitiveLine.getAll(); });
const vias  = await safe(function(){ return eda.pcb_PrimitiveVia.getAll(); });
const comps = await safe(function(){ return eda.pcb_PrimitiveComponent.getAll(); });
const pours = await safe(function(){ return eda.pcb_PrimitivePour.getAll(); });
const poured = await safe(function(){ return eda.pcb_PrimitivePoured.getAll(); });
const gv = function(o, m, d) { try { const f = o[m]; return typeof f === 'function' ? f.call(o) : (o[m] !== undefined ? o[m] : d); } catch (e) { return d; } };
let totalLen = 0, angOk = 0, angBad = 0;
const segs = [], widths = [], byLayer = {}, xs = [], ys = [];
for (const l of lines) {
  const x0 = +gv(l,'getState_StartX',0), y0 = +gv(l,'getState_StartY',0), x1 = +gv(l,'getState_EndX',0), y1 = +gv(l,'getState_EndY',0);
  const w = +gv(l,'getState_LineWidth',0), lay = gv(l,'getState_Layer',null);
  const L = Math.hypot(x1 - x0, y1 - y0);
  totalLen += L; if (L > 0) segs.push(L);
  let r = Math.atan2(y1 - y0, x1 - x0) * 180 / Math.PI; r = (r % 360 + 360) % 360;
  let good = false;
  const ks = [0,45,90,135,180,225,270,315];
  for (let i = 0; i < ks.length; i++) { let d = ((r - ks[i] + 180) % 360 + 360) % 360 - 180; if (Math.abs(d) <= 3) { good = true; break; } }
  if (good) angOk++; else angBad++;
  if (w) widths.push(w);
  byLayer[String(lay)] = (byLayer[String(lay)] || 0) + L;
  xs.push(x0, x1); ys.push(y0, y1);
}
for (const v of vias) { xs.push(+gv(v,'getState_X',0)); ys.push(+gv(v,'getState_Y',0)); }
segs.sort(function(p,q){return p-q;}); widths.sort(function(p,q){return p-q;});
const qq = function(arr, p) { if (!arr.length) return null; return +arr[Math.min(arr.length-1, Math.round(p*(arr.length-1)))].toFixed(2); };
let minx=0,miny=0,maxx=0,maxy=0;
if (xs.length) { minx=Math.min.apply(null,xs); maxx=Math.max.apply(null,xs); miny=Math.min.apply(null,ys); maxy=Math.max.apply(null,ys); }
const layKeys = Object.keys(byLayer);
const lenBy = [];
for (const k of layKeys) lenBy.push([k, Math.round(byLayer[k])]);
lenBy.sort(function(p,q){return q[1]-p[1];});
return {
  tracks: lines.length, vias: vias.length, components: comps.length,
  pours: pours.length, poured: poured.length,
  total_len_mil: Math.round(totalLen),
  angle_ok_ratio: (angOk + angBad) ? +(angOk/(angOk+angBad)).toFixed(4) : null,
  angle_bad: angBad,
  seg_p50: qq(segs,.5), seg_avg: segs.length ? +(segs.reduce(function(s,x){return s+x},0)/segs.length).toFixed(1) : null,
  w_p10: qq(widths,.1), w_p50: qq(widths,.5), w_p90: qq(widths,.9),
  len_by_layer: lenBy.slice(0,8),
  bbox: xs.length ? [minx,miny,maxx,maxy] : null
};
