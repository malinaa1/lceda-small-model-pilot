const comps = await eda.sch_PrimitiveComponent.getAll();
const items = [];
for (const c of comps || []) {
  items.push({
    primitiveId: c.getState_PrimitiveId(),
    designator: c.getState_Designator(),
    name: c.getState_Name(),
    x: c.getState_X(),
    y: c.getState_Y(),
    rotation: c.getState_Rotation(),
  });
}
return { count: items.length, items };
