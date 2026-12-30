const stats = async function() {
  const safe = async function(fn){ try { const r = await fn(); return Array.isArray(r) ? r : (r && Array.isArray(r.items) ? r.items : []); } catch(e){ return []; } };
  const lines = await safe(function(){ return eda.pcb_PrimitiveLine.getAll(); });
  const vias  = await safe(function(){ return eda.pcb_PrimitiveVia.getAll(); });
  const comps = await safe(function(){ return eda.pcb_PrimitiveComponent.getAll(); });
  const pours = await safe(function(){ return eda.pcb_PrimitivePour.getAll(); });
  const poured= await safe(function(){ return eda.pcb_PrimitivePoured.getAll(); });
  const gv = function(o,m,d){ try { const f=o[m]; return typeof f==='function' ? f.call(o) : (o[m]!==undefined?o[m]:d); } catch(e){ return d; } };
  let totalLen=0, angOk=0, angBad=0; const segs=[], widths=[], byLayer={}, xs=[], ys=[];
  for (const l of lines) {
    const x0=+gv(l,'getState_StartX',0), y0=+gv(l,'getState_StartY',0), x1=+gv(l,'getState_EndX',0), y1=+gv(l,'getState_EndY',0);
    const w=+gv(l,'getState_LineWidth',0), lay=gv(l,'getState_Layer',null);
    const L=Math.hypot(x1-x0,y1-y0); totalLen+=L; if(L>0) segs.push(L);
    let r=Math.atan2(y1-y0,x1-x0)*180/Math.PI; r=(r%360+360)%360;
    let good=false; const ks=[0,45,90,135,180,225,270,315];
    for(let i=0;i<ks.length;i++){ const d=((r-ks[i]+180)%360+360)%360-180; if(Math.abs(d)<=3){good=true;break;} }
    if(good) angOk++; else angBad++;
    if(w) widths.push(w); byLayer[String(lay)]=(byLayer[String(lay)]||0)+L; xs.push(x0,x1); ys.push(y0,y1);
  }
  for (const v of vias){ xs.push(+gv(v,'getState_X',0)); ys.push(+gv(v,'getState_Y',0)); }
  segs.sort(function(p,q){return p-q;}); widths.sort(function(p,q){return p-q;});
  const qq=function(a,p){ return a.length? +a[Math.min(a.length-1,Math.round(p*(a.length-1)))].toFixed(2): null; };
  let bbox=null; if(xs.length) bbox=[Math.min.apply(null,xs),Math.min.apply(null,ys),Math.max.apply(null,xs),Math.max.apply(null,ys)];
  const lenBy=[]; for(const k of Object.keys(byLayer)) lenBy.push([k,Math.round(byLayer[k])]); lenBy.sort(function(p,q){return q[1]-p[1];});
  return { tracks: lines.length, vias: vias.length, components: comps.length, pours: pours.length, poured: poured.length,
    total_len_mil: Math.round(totalLen), angle_ok_ratio: (angOk+angBad)? +(angOk/(angOk+angBad)).toFixed(4): null, angle_bad: angBad,
    seg_p50: qq(segs,.5), seg_avg: segs.length? +(segs.reduce(function(s,x){return s+x},0)/segs.length).toFixed(1): null,
    w_p10: qq(widths,.1), w_p50: qq(widths,.5), w_p90: qq(widths,.9), len_by_layer: lenBy.slice(0,8), bbox: bbox };
};
const info = await eda.dmt_Project.getCurrentProjectInfo();
const cands = [];
JSON.stringify(info, function(k, v) {
  if (v && typeof v === 'object' && typeof v.uuid === 'string') {
    const t = JSON.stringify([v.name, v.title, v.type, v.docType, v.documentType]);
    if (t && /pcb/i.test(t)) cands.push(v.uuid);
    else if (typeof v.uuid === 'string' && !/sch|原理图|schematic/i.test(t)) cands.push(v.uuid);
  }
  return v;
});
cands = cands.filter(function(x, i){ return cands.indexOf(x) === i; });
let tried = [], best = null;
for (let i = 0; i < Math.min(cands.length, 8); i++) {
  try {
    const tid = await eda.dmt_EditorControl.openDocument(cands[i]);
    if (!tid) { tried.push([cands[i], 'no-tab']); continue; }
    await eda.dmt_EditorControl.activateDocument(tid);
    await eda.dmt_EditorControl.waitForDocumentReady(tid, 20000);
    const s = await stats();
    tried.push([cands[i], s.tracks]);
    if (s.tracks > 0) { best = s; best.pcb_uuid = cands[i]; break; }
  } catch (e) { tried.push([cands[i], 'err:' + ('' + e).slice(0,40)]); }
}
return { picked: best ? best.pcb_uuid : null, cands: cands.length, tried: tried, stats: best };
