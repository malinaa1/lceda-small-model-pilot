const a = __CLI__.args || {};
const net = a.net || "";
const x = Number(a.x);
const y = Number(a.y);
const holeDiameter = Number(a.holeDiameter);
const diameter = Number(a.diameter);

if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(holeDiameter) || !Number.isFinite(diameter)) {
  throw new Error("add_via 需要 x/y/holeDiameter/diameter，单位 mil");
}

const via = await eda.pcb_PrimitiveVia.create(net, x, y, holeDiameter, diameter);
return {
  primitiveId: via.getState_PrimitiveId(),
  net: via.getState_Net(),
  x: via.getState_X(),
  y: via.getState_Y(),
  holeDiameter: via.getState_HoleDiameter(),
  diameter: via.getState_Diameter(),
};
