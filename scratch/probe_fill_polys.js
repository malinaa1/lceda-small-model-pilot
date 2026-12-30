const fills = await eda.pcb_PrimitivePoured.getAll();
const out = [];
for (const f of fills) {
  const pf = f.getState_PourFills();
  out.push({layer: f.getState_Layer(), net: f.getState_Net(), fillPolys: Array.isArray(pf) ? pf.length : typeof pf, sample: Array.isArray(pf) && pf[0] ? (pf[0].getSource ? pf[0].getSource() : String(pf[0]).slice(0,200)) : null});
}
return out;
