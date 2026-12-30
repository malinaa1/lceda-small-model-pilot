const F = eda.pcb_PrimitiveFill;
const o = { statics: Object.keys(F).filter(k=>typeof F[k]==="function") };
const all = await F.getAll();
o.count = all.length;
if (all.length) { o.inst = Object.keys(all[0]).filter(k=>/state|State/i.test(k)); }
return JSON.stringify(o).slice(0,1200);
