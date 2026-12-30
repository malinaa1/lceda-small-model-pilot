const comps = await eda.pcb_PrimitiveComponent.getAll();
const out = [];
for (const c of comps) {
  for (const p of (await c.getAllPins()) || []) {
    let h = null;
    try { h = p.getState_Hole(); } catch (e) { h = "ERR"; }
    if (h) out.push({ des: c.getState_Designator(), num: p.getState_PadNumber(), x: p.getState_X(), y: p.getState_Y(), hole: h, pad: p.getState_Pad() });
  }
}
return out.slice(0, 40);
