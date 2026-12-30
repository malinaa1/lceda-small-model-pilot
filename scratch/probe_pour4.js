const out = {};
try {
  const ps = await eda.pcb_PrimitivePour.getAll();
  out.pours = [];
  for (const p of ps) {
    const o = {};
    try { o.name = p.PourName; } catch(e){ o.nameErr = 1; }
    try { o.layer = p.Layer; } catch(e){}
    try { o.net = p.Net; } catch(e){}
    try { o.method = p.PourFillMethod; } catch(e){}
    try { o.priority = p.PourPriority; } catch(e){}
    try { o.state = JSON.stringify(p.getState()).slice(0, 800); } catch(e) { o.stateErr = String(e).slice(0,80); }
    out.pours.push(o);
  }
} catch(e) { out.err = String(e); }
return JSON.stringify(out);