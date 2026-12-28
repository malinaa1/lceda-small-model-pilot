const a = __CLI__.args || {};
const designator = a.designator;
const x = Number(a.x);
const y = Number(a.y);

if (!designator || !Number.isFinite(x) || !Number.isFinite(y)) {
  throw new Error("move_component 需要 designator/x/y，单位 mil");
}

const comps = await eda.pcb_PrimitiveComponent.getAll();
const comp = (comps || []).find((c) => c.getState_Designator() === designator);
if (!comp) throw new Error("未找到器件：" + designator);

comp.setState_X(x);
comp.setState_Y(y);
await comp.done();

return {
  primitiveId: comp.getState_PrimitiveId(),
  designator: comp.getState_Designator(),
  x: comp.getState_X(),
  y: comp.getState_Y(),
};
