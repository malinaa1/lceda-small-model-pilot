const ps = await eda.pcb_PrimitivePour.getAll();
const out = [];
for (const p of ps) {
  out.push({ n: await p.getState_PourName(), l: await p.getState_Layer(), poly: await p.getState_ComplexPolygon() });
}
return JSON.stringify(out);
