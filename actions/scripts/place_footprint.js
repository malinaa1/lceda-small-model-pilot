const a = __CLI__.args || {};
const lcsc = a.lcsc;
const designator = a.designator;
const x = Number(a.x);
const y = Number(a.y);
const rotation = Number(a.rotation || 0);
const layer = Number(a.layer || 1);

if (!lcsc || !designator || !Number.isFinite(x) || !Number.isFinite(y)) {
  throw new Error("place_footprint 需要 lcsc/designator/x/y，单位 mil");
}

const devices = await eda.lib_Device.searchByProperties(
  { supplierId: lcsc },
  undefined,
  undefined,
  undefined,
  5,
  1
);
if (!devices || devices.length === 0) {
  throw new Error("未在器件库中找到：" + lcsc);
}

const sysLibUuid = await eda.lib_LibrariesList.getSystemLibraryUuid();
const comp = await eda.pcb_PrimitiveComponent.create(
  { libraryUuid: sysLibUuid, uuid: devices[0].uuid },
  layer,
  x,
  y,
  rotation,
  false
);

if (designator) {
  comp.setState_Designator(designator);
  await comp.done();
}

return {
  primitiveId: comp.getState_PrimitiveId(),
  designator: comp.getState_Designator(),
  name: comp.getState_Name(),
  supplierId: comp.getState_SupplierId(),
  x: comp.getState_X(),
  y: comp.getState_Y(),
  rotation: comp.getState_Rotation(),
};
