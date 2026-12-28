const a = __CLI__.args || {};
const type = a.type;
const primitiveIds = a.primitiveIds || [];

if (!type || !Array.isArray(primitiveIds) || primitiveIds.length === 0) {
  throw new Error("delete_primitives 需要 type 与 primitiveIds");
}

let result = false;
if (type === "component") {
  result = await eda.pcb_PrimitiveComponent.delete(primitiveIds);
} else if (type === "line") {
  result = await eda.pcb_PrimitiveLine.delete(primitiveIds);
} else if (type === "polyline") {
  result = await eda.pcb_PrimitivePolyline.delete(primitiveIds);
} else if (type === "via") {
  result = await eda.pcb_PrimitiveVia.delete(primitiveIds);
} else {
  throw new Error("不支持的图元类型：" + type);
}
return { deleted: Boolean(result), primitiveIds };
