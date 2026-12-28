const a = __CLI__.args || {};
const designator = a.designator;
const projectId = a.project_uuid;
const schematicName = a.schematic_name;
const pageName = a.schematic_page_name;

if (!projectId || !schematicName || !pageName) {
  throw new Error("get_schematic_component_pins 需要 project_uuid/schematic_name/schematic_page_name");
}

const comps = await eda.sch_PrimitiveComponent.getAll();
const items = [];
for (const c of comps || []) {
  const d = c.getState_Designator();
  if (designator && d !== designator) continue;
  const primitiveId = c.getState_PrimitiveId();

  let pins = [];
  try {
    const result = await eda.sch_SourcePin.getGeometry({
      projectId,
      schematicName,
      pageName,
      primitiveId,
    });
    pins = (result && result.ok !== false ? result.value || [] : []).map((p) => ({
      pinId: p.pinId,
      pinNumber: p.pinNumber,
      pinName: p.pinName,
      x: p.x,
      y: p.y,
      side: p.side,
      length: p.length,
      direction: p.direction,
      bodyBBox: p.bodyBBox,
    }));
  } catch (e) {
    pins = [];
  }

  items.push({
    primitiveId,
    designator: d,
    net: c.getState_Net ? c.getState_Net() : null,
    x: c.getState_X(),
    y: c.getState_Y(),
    pins,
  });
}
return { count: items.length, items };
