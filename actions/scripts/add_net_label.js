const a = __CLI__.args || {};
const net = a.net_name;
const x = Number(a.x);
const y = Number(a.y);
const projectId = a.project_uuid;
const schematicName = a.schematic_name;
const pageName = a.schematic_page_name;

if (!net || !Number.isFinite(x) || !Number.isFinite(y) || !projectId || !schematicName || !pageName) {
  throw new Error("add_net_label 需要 net_name/x/y 以及 project_uuid/schematic_name/schematic_page_name");
}

const result = await eda.sch_SourcePrimitiveAttribute.addNetLabel({
  projectId,
  schematicName,
  pageName,
  net,
  x,
  y,
});
if (!result || result.ok === false) {
  throw new Error("网络标签写入失败：" + JSON.stringify(result?.error || result));
}
return {
  primitiveId: (result.value && result.value.primitiveId) ? result.value.primitiveId : result.value,
  net,
  x,
  y,
};
