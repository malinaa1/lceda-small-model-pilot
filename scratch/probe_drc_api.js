// 摸 pcb_Drc 的完整 API 表面，并核对"Drc 报的 id 是否还存在"这件事本身
const names = [];
let o = Object.getPrototypeOf(eda.pcb_Drc);
while (o && o !== Object.prototype) {
  for (const k of Object.getOwnPropertyNames(o)) if (!names.includes(k)) names.push(k);
  o = Object.getPrototypeOf(o);
}
const out = { methods: names.filter((n) => typeof eda.pcb_Drc[n] === "function") };
const ids = new Set();
for (const l of await eda.pcb_PrimitiveLine.getAll()) ids.add(l.getState_PrimitiveId());
out.lineCount = ids.size;
out.hasMerged = [];
// 上一次 DRC 报的 6 个 id 里，现在还在不在
for (const id of ["a93a433038bdf3f7", "7f644641499f5a2e", "dee3e3b5c05d9907"]) out.hasMerged.push([id, ids.has(id)]);
return out;
