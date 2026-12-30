const names = [];
for (const k of Object.getOwnPropertyNames(eda)) {
  if (k.startsWith("pcb_") || k.startsWith("lib_")) names.push(k);
}
const more = {};
for (const ns of ["pcb_ManufactureData", "pcb_Document"]) {
  try {
    more[ns] = Object.getOwnPropertyNames(eda[ns]).concat(
      Object.getOwnPropertyNames(Object.getPrototypeOf(eda[ns]) || {})
    ).filter((k) => typeof eda[ns][k] === "function");
  } catch (e) {
    more[ns] = String(e).slice(0, 80);
  }
}
return { names, more };
