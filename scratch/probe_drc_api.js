const names = [];
let o = Object.getPrototypeOf(eda.pcb_Drc);
while (o && o !== Object.prototype) {
  for (const k of Object.getOwnPropertyNames(o)) if (!names.includes(k)) names.push(k);
  o = Object.getPrototypeOf(o);
}
const out = { methods: names.filter((n) => typeof eda.pcb_Drc[n] === "function") };
try {
  const r = await eda.pcb_Drc.check();
  out.check = r === null ? "null" : (typeof r === "object" ? Object.keys(r).slice(0, 12) : String(r));
} catch (e) {
  out.checkErr = String(e).slice(0, 120);
}
return out;
