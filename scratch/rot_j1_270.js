const comps = await eda.pcb_PrimitiveComponent.getAll();
const c = comps.find((x) => x.getState_Designator() === "J1");
c.setState_Rotation(270);
await c.done();
return { rot: c.getState_Rotation(), x: c.getState_X(), y: c.getState_Y() };
