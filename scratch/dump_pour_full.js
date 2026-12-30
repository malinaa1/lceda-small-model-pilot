const o = [];
for (const p of await eda.pcb_PrimitivePour.getAll()) {
  const s = await p.getState();
  o.push({ name: await p.getState_PourName(), s: JSON.stringify(s) });
}
return JSON.stringify(o).slice(0, 3000);
