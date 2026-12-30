const ps = await eda.pcb_PrimitivePour.getAll();
const o = {};
o.n = ps.length;
const p = ps[0];
o.proto = Object.getOwnPropertyNames(Object.getPrototypeOf(p)).join("|");
o.own = Object.keys(p).join("|");
for (const k of Object.getOwnPropertyNames(Object.getPrototypeOf(p))) {
  if (k.indexOf("getState") === 0) {
    try { o[k] = JSON.stringify(await p[k]()).slice(0, 120); } catch(e) { o[k] = "ERR"; }
  }
}
return JSON.stringify(o).slice(0, 3000);