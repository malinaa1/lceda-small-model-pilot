const comps = await eda.pcb_PrimitiveComponent.getAll();
const out = {};
for (const des of ["J1", "R1", "U1", "BT1", "S1"]) {
  const c = comps.find((x) => x.getState_Designator() === des);
  if (!c) { out[des] = "missing"; continue; }
  const pins = (await c.getAllPins()) || [];
  const rows = [];
  for (const p of pins.slice(0, 6)) {
    let pad = null;
    try { pad = p.getState_Pad(); } catch (e) { pad = "ERR"; }
    rows.push({
      num: p.getState_PadNumber(),
      layer: p.getState_Layer(),
      x: p.getState_X(),
      y: p.getState_Y(),
      padType: p.getState_PadType(),
      pad: pad,
    });
  }
  out[des] = rows;
}
return out;
