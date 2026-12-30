var o = {};
o.create = String(eda.pcb_PrimitivePour.create).slice(0, 500);
o.rebuild = String(eda.pcb_PrimitivePour.prototype.rebuildCopperRegion || "").slice(0, 400);
var ps = await eda.pcb_PrimitivePour.getAll();
var proto = Object.getOwnPropertyNames(Object.getPrototypeOf(ps[0]));
o.methods = proto.join(" | ");
return JSON.stringify(o).slice(0, 1400);
