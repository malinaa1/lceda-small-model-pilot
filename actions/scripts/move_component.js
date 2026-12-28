const a = __CLI__.args || {};
const designator = a.designator;
const x = Number(a.x);
const y = Number(a.y);
const hasRotation = a.rotation !== undefined && a.rotation !== null && a.rotation !== "";
const rotation = hasRotation ? Number(a.rotation) : null;
const hasLayer = a.layer !== undefined && a.layer !== null && a.layer !== "";
const layer = hasLayer ? Number(a.layer) : null;

if (!designator || !Number.isFinite(x) || !Number.isFinite(y)) {
  throw new Error("move_component 需要 designator/x/y，单位 mil");
}
if (hasRotation && !Number.isFinite(rotation)) {
  throw new Error("rotation 必须是数字（单位度），例如 0/90/180/270");
}
if (hasLayer && layer !== 1 && layer !== 2) {
  throw new Error("layer 只能是 1（顶层）或 2（底层，即翻面）");
}

const comps = await eda.pcb_PrimitiveComponent.getAll();
const comp = (comps || []).find((c) => c.getState_Designator() === designator);
if (!comp) throw new Error("未找到器件：" + designator);

comp.setState_X(x);
comp.setState_Y(y);
if (hasRotation) {
  comp.setState_Rotation(rotation);
}
if (hasLayer) {
  comp.setState_Layer(layer);
}
await comp.done();

return {
  primitiveId: comp.getState_PrimitiveId(),
  designator: comp.getState_Designator(),
  x: comp.getState_X(),
  y: comp.getState_Y(),
  rotation: comp.getState_Rotation(),
  layer: comp.getState_Layer(),
  footprint: comp.getState_Footprint ? comp.getState_Footprint() : null,
};
