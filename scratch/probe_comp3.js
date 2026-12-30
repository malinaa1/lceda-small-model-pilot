const cs = await eda.pcb_PrimitiveComponent.getAll();
const out = [];
for (const c of cs) {
  const d = await c.getState_Designator(); const x = await c.getState_X(); const y = await c.getState_Y();
  const r = await c.getState_Rotation(); const L = await c.getState_Layer();
  out.push([d, Math.round(x), Math.round(y), r, L]);
}
return JSON.stringify(out);
