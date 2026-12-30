const pours = await eda.pcb_PrimitivePour.getAll();
const out = [];
for (const p of pours) {
  const keys = Object.getOwnPropertyNames(Object.getPrototypeOf(p)).filter(k=>k.startsWith("getState_")||k.startsWith("setState_"));
  out.push({name:p.getState_PourName(), layer:p.getState_Layer(), net: (p.getState_Net&&p.getState_Net())||null, apis: keys});
}
const fills = await eda.pcb_PrimitivePoured.getAll();
const f = fills[0];
const fkeys = f ? Object.getOwnPropertyNames(Object.getPrototypeOf(f)).filter(k=>k.startsWith("getState_")) : [];
return {pours: out, fillCount: fills.length, fillApis: fkeys};
