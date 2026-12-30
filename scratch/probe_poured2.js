const out = {};
try { out.pourCount = (await eda.pcb_PrimitivePour.getAll()).length; } catch(e) { out.pourErr = String(e); }
try {
  const pd = await eda.pcb_PrimitivePoured.getAll();
  out.pouredCount = pd.length;
  out.poured = pd.slice(0, 6).map(p => {
    const o = {};
    const keys = Object.getOwnPropertyNames(Object.getPrototypeOf(p));
    o.keys = keys.join(",");
    try { o.layer = p.Layer; } catch(e){}
    try { o.state = JSON.stringify(p.getState()).slice(0, 300); } catch(e) { o.stateErr = String(e).slice(0,100); }
    return o;
  });
} catch(e) { out.pouredErr = String(e); }
try {
  const pl = await eda.pcb_PrimitivePolyline.getAll();
  out.polylineCount = pl.length;
  out.polylines = pl.map(p => { try { return {layer: p.Layer, state: JSON.stringify(p.getState()).slice(0,200)}; } catch(e){ return String(e).slice(0,80);} });
} catch(e) { out.polyErr = String(e); }
return JSON.stringify(out);