const comps = await eda.pcb_PrimitiveComponent.getAll();
const c = comps.find((x) => x.getState_Designator() === "J1") || comps[0];
const pins = (await c.getAllPins()) || [];
const p = pins[0];
const names = [];
let o = Object.getPrototypeOf(p);
while (o && o !== Object.prototype) {
  for (const k of Object.getOwnPropertyNames(o)) if (!names.includes(k)) names.push(k);
  o = Object.getPrototypeOf(o);
}
const sample = {};
for (const n of names) {
  if (!/^get/.test(n)) continue;
  if (/^(getOwnProperty|getState)\b/.test(n) && names.includes(n)) { /* keep */ }
  try {
    if (typeof p[n] !== "function") continue;
    const v = p[n]();
    if (v === null || ["string", "number", "boolean"].includes(typeof v)) sample[n] = v;
    else if (typeof v === "object") sample[n] = "obj:" + (Array.isArray(v) ? `arr${v.length}` : Object.keys(v).slice(0, 6).join(","));
  } catch (e) { sample[n] = "ERR:" + String(e).slice(0, 30); }
}
return { methods: names, sample };
