const comps = await eda.sch_PrimitiveComponent.getAll();
const items = [];
for (const c of comps || []) {
  items.push({
    primitiveId: c.getState_PrimitiveId(),
    designator: c.getState_Designator(),
    name: c.getState_Name(),
    componentType: c.getState_ComponentType ? c.getState_ComponentType() : null,
    x: c.getState_X(),
    y: c.getState_Y(),
    rotation: c.getState_Rotation(),
    mirror: c.getState_Mirror ? c.getState_Mirror() : null,
    props: c.getState_OtherProperty ? c.getState_OtherProperty() : null,
  });
}
return { count: items.length, items };
