const a = __CLI__.args || {};
const devices = await eda.lib_Device.searchByProperties({ supplierId: a.lcsc }, undefined, undefined, undefined, 5, 1);
if (!devices || devices.length === 0) throw new Error("lib miss " + a.lcsc);
const sysLibUuid = await eda.lib_LibrariesList.getSystemLibraryUuid();
const dev = devices[0];
const deviceRef = {
  ...dev,
  libraryUuid: dev.libraryUuid || sysLibUuid,
  symbol: { ...dev.symbol, libraryUuid: dev.symbol?.libraryUuid || sysLibUuid },
  footprint: dev.footprint ? { ...dev.footprint, libraryUuid: dev.footprint?.libraryUuid || sysLibUuid } : undefined,
};
const addPcb = a.addPcb === undefined ? false : Boolean(a.addPcb);
const comp = await eda.sch_PrimitiveComponent.create(deviceRef, a.x, a.y, undefined, 0, false, true, addPcb);
comp.setState_Designator(a.designator);
await comp.done();
return { id: comp.getState_PrimitiveId(), des: comp.getState_Designator(), addPcb };
