function methods(o) {
  const seen = new Set();
  let p = o;
  while (p && p !== Object.prototype) {
    for (const k of Object.getOwnPropertyNames(p)) if (k !== "constructor") seen.add(k);
    p = Object.getPrototypeOf(p);
  }
  return [...seen].sort();
}
const comps = await eda.pcb_PrimitiveComponent.getAll();
const c = comps[0];
const all = methods(c);
// 把所有无参 getter 值都读一遍，看有没有真实尺寸
const vals = {};
for (const k of all) {
  if (!k.startsWith("getState_")) continue;
  try {
    const r = typeof c[k] === "function" ? await c[k]() : c[k];
    if (r === null || ["number", "string", "boolean"].includes(typeof r)) vals[k] = r;
    else vals[k] = JSON.stringify(r).slice(0, 120);
  } catch (e) { vals[k] = "ERR"; }
}
return { all, vals };
