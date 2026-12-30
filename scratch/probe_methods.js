const ps = await eda.pcb_PrimitivePour.getAll();
const p = ps[0];
let names = [];
let o = p;
while (o && o !== Object.prototype) {
  names = names.concat(Object.getOwnPropertyNames(o));
  o = Object.getPrototypeOf(o);
}
names = [...new Set(names)].filter(n => n.startsWith("get") || n.startsWith("set"));
return JSON.stringify(names);
