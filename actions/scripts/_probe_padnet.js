const comps = await eda.pcb_PrimitiveComponent.getAll();
const out = [];
for (const c of comps) {
  const des = c.getState_Designator ? c.getState_Designator() : null;
  const pins = (await c.getAllPins()) || [];
  const rows = [];
  for (const p of pins) {
    let net = null;
    try {
      net = p.getState_Net ? p.getState_Net() : null;
    } catch (e) {
      net = "ERR:" + e.message;
    }
    rows.push({
      num: p.getState_PinNumber ? p.getState_PinNumber() : null,
      name: p.getState_PinName ? p.getState_PinName() : null,
      net,
      x: p.getState_X ? p.getState_X() : null,
      y: p.getState_Y ? p.getState_Y() : null,
    });
  }
  out.push({ designator: des, pins: rows });
}
return { components: out };
