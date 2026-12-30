function methods(o) {
  const seen = new Set();
  let p = o;
  while (p && p !== Object.prototype) {
    for (const k of Object.getOwnPropertyNames(p)) {
      if (k !== "constructor" && typeof o[k] === "function") seen.add(k);
    }
    p = Object.getPrototypeOf(p);
  }
  return [...seen].sort();
}
const names = Object.keys(eda).filter((k) => /fill|pour|copper|region|plane/i.test(k));
const out = {};
for (const n of names) out[n] = methods(eda[n]);
return { names, out };
