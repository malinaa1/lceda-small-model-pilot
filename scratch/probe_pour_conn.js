var all = await eda.pcb_PrimitivePour.getAll();
var arr = Array.isArray(all) ? all : ((all && all.data) || []);
var inst = arr.length ? arr[0] : null;
var proto = inst ? Object.getPrototypeOf(inst) : null;
var chain = [];
var p = proto;
while (p && chain.length < 5) { chain.push(Object.getOwnPropertyNames(p).join(" | ")); p = Object.getPrototypeOf(p); }
var out = {
  count: arr.length,
  firstKeys: inst ? Object.keys(inst).join(" | ") : null,
  protoChain: chain,
};
return JSON.stringify(out, null, 1);
