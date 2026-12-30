const drc = eda.pcb_Drc;
const out = {};
try {
  const r = await drc.checkDetailed();
  out.detailedType = typeof r;
  out.detailed = JSON.stringify(r).slice(0, 500);
} catch (e) { out.detailedErr = String(e).slice(0, 200); }
try {
  const g = await drc.getDrcResult();
  out.resultType = typeof g;
  out.result = JSON.stringify(g).slice(0, 200);
  if (g && typeof g === "object") {
    out.keys = Object.keys(g);
    if (Array.isArray(g.errors)) out.errSample = JSON.stringify(g.errors.slice(0, 5)).slice(0, 900);
    if (Array.isArray(g.items)) out.itemSample = JSON.stringify(g.items.slice(0, 5)).slice(0, 900);
  }
} catch (e) { out.resultErr = String(e).slice(0, 200); }
return out;
