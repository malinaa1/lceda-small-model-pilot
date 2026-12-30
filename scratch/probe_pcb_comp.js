const a = __CLI__.args || {};
const comps = await eda.pcb_PrimitiveComponent.getAll();
const out = [];
for (const c of comps.slice(0, 40)) {
  const names = [];
  let proto = c;
  while (proto) {
    for (const k of Object.getOwnPropertyNames(proto)) {
      if (typeof c[k] === "function" && k.startsWith("getState_")) names.push(k);
    }
    proto = Object.getPrototypeOf(proto);
  }
  const rec = { designator: c.getState_Designator() };
  for (const k of new Set(names)) {
    try {
      const v = c[k]();
      if (v === null || v === undefined) continue;
      if (typeof v === "object") rec[k] = JSON.stringify(v).slice(0, 160);
      else rec[k] = v;
    } catch (e) { rec[k] = "ERR:" + String(e).slice(0, 40); }
  }
  out.push(rec);
}
return { n: comps.length, sample: out[0] || null, keys: out[0] ? Object.keys(out[0]) : [] };
