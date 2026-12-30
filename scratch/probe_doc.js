function fns(ns) {
  const out = new Set();
  let p = ns;
  while (p && p !== Object.prototype) {
    for (const k of Object.getOwnPropertyNames(p)) if (typeof ns[k] === "function") out.add(k);
    p = Object.getPrototypeOf(p);
  }
  return [...out].filter((k) => k !== "constructor");
}
return {
  Document: fns(eda.pcb_Document),
  Drc: fns(eda.pcb_Drc),
  Net: fns(eda.pcb_Net),
  Layer: fns(eda.pcb_Layer),
};
