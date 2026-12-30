const comps = await eda.pcb_PrimitiveComponent.getAll();
return comps.map((c) => ({ des: c.getState_Designator(), id: c.getState_PrimitiveId() }));
