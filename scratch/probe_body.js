const comps = await eda.pcb_PrimitiveComponent.getAll();
const bt = comps.find((c) => c.getState_Designator() === "BT1");
const names = [];
let o = Object.getPrototypeOf(bt);
while (o && o !== Object.prototype) {
  for (const k of Object.getOwnPropertyNames(o)) if (!names.includes(k)) names.push(k);
  o = Object.getPrototypeOf(o);
}
const sample = {};
for (const n of names) {
  if (!/Bound|Box|Size|Width|Height|Courtyard|Body|Outline|Area/i.test(n)) continue;
  try {
    if (typeof bt[n] !== "function") { sample[n] = "notfn:" + typeof bt[n]; continue; }
    const v = bt[n]();
    sample[n] = (v && typeof v === "object") ? ("obj:" + JSON.stringify(v).slice(0, 200)) : v;
  } catch (e) { sample[n] = "ERR:" + String(e).slice(0, 40); }
}
return { candidates: names.filter((n) => /Bound|Box|Size|Width|Height|Courtyard|Body|Outline|Area/i.test(n)), sample };
