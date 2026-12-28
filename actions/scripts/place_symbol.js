const a = __CLI__.args || {};
const lcsc = a.lcsc;
const designator = a.designator;
const x = Number(a.x);
const y = Number(a.y);
const rotation = Number(a.rotation || 0);
const mirror = Boolean(a.mirror);

if (!lcsc || !designator || !Number.isFinite(x) || !Number.isFinite(y)) {
  throw new Error("place_symbol 需要 lcsc/designator/x/y（原理图坐标单位 10mil）");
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
if (!devices[0].symbol?.uuid) {
  throw new Error("器件没有可用的原理图符号：" + lcsc);
}

const deviceRef = {
  ...devices[0],
  libraryUuid: devices[0].libraryUuid || sysLibUuid,
  symbol: {
    ...devices[0].symbol,
    libraryUuid: devices[0].symbol?.libraryUuid || sysLibUuid,
  },
  footprint: devices[0].footprint
    ? {
        ...devices[0].footprint,
        libraryUuid: devices[0].footprint?.libraryUuid || sysLibUuid,
      }
    : undefined,
};

const comp = await eda.sch_PrimitiveComponent.create(
  deviceRef,
  x,
  y,
  undefined,
  rotation,
  mirror,
  true,
  true
);

comp.setState_Designator(designator);
await comp.done();

return {
  primitiveId: comp.getState_PrimitiveId(),
  designator: comp.getState_Designator(),
  supplierId: comp.getState_SupplierId(),
  name: comp.getState_Name(),
  x: comp.getState_X(),
  y: comp.getState_Y(),
  rotation: comp.getState_Rotation(),
};
