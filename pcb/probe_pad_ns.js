function methods(o) {
  const seen = new Set();
  let p = o;
  while (p && p !== Object.prototype) {
    for (const k of Object.getOwnPropertyNames(p)) if (k !== "constructor") seen.add(k);
    p = Object.getPrototypeOf(p);
  }
  return [...seen].sort();
}
const ns = Object.keys(eda).filter((k) => /Pad/i.test(k));
const out = { ns, methods: {} };
for (const n of ns) out.methods[n] = methods(eda[n]).slice(0, 40);
let sample = null;
try {
  const pads = await eda.pcb_PrimitivePad.getAll();
  sample = { n: pads.length, first: JSON.stringify(pads[0]).slice(0, 300) };
  const p0 = pads[0];
  const keys = methods(p0).filter((k) => k.startsWith("getState_"));
  const vals = {};
  for (const k of keys) {
    try { vals[k] = await p0[k](); } catch (e) { vals[k] = "ERR"; }
  }
  sample.vals = vals;
} catch (e) {
  sample = { err: String(e).slice(0, 200) };
}
return { out, sample };
