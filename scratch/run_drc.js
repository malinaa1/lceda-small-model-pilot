const out = {};
try {
  const r = await eda.pcb_Drc.checkDetailed();
  out.checkDetailedType = typeof r;
  out.checkDetailed = (function () {
    try {
      const s = JSON.stringify(r);
      return s && s.length > 4000 ? s.slice(0, 4000) : r;
    } catch (e) { return String(r); }
  })();
} catch (e) { out.checkDetailedErr = String(e).slice(0, 200); }
try {
  const g = await eda.pcb_Drc.getDrcResult();
  out.getType = typeof g;
  out.get = (function () {
    try { const s = JSON.stringify(g); return s && s.length > 4000 ? s.slice(0, 4000) : g; } catch (e) { return String(g); }
  })();
} catch (e) { out.getErr = String(e).slice(0, 200); }
return out;
