const a = __CLI__.args || {};
const type = a.type;
const primitiveIds = a.primitiveIds || [];

if (!type || !Array.isArray(primitiveIds) || primitiveIds.length === 0) {
  throw new Error("delete_schematic_primitives 需要 type 与 primitiveIds");
}

if (type === "component") {
  const ok = await eda.sch_PrimitiveComponent.delete(primitiveIds);
  return { deleted: Boolean(ok), primitiveIds };
}
if (type === "wire") {
  const ok = await eda.sch_PrimitiveWire.delete(primitiveIds);
  return { deleted: Boolean(ok), primitiveIds };
}
if (type === "text") {
  const ok = await eda.sch_PrimitiveText.delete(primitiveIds);
  return { deleted: Boolean(ok), primitiveIds };
}
if (type === "rectangle") {
  const ok = await eda.sch_PrimitiveRectangle.delete(primitiveIds);
  return { deleted: Boolean(ok), primitiveIds };
}
if (type === "netlabel") {
  const removed = [];
  for (const primitiveId of primitiveIds) {
    const result = await eda.sch_SourcePrimitiveAttribute.removeNetLabel({
      projectId: a.project_uuid,
      schematicName: a.schematic_name,
      pageName: a.schematic_page_name,
      primitiveId,
    });
    if (result && result.ok !== false) removed.push(primitiveId);
  }
  return { deleted: removed.length === primitiveIds.length, removed, primitiveIds };
}
throw new Error("不支持删除的原理图图元类型：" + type);
