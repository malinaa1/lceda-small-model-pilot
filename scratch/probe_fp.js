const comps = await eda.pcb_PrimitiveComponent.getAll();
const out = {};
for (const des of ["BT1", "R1", "U1"]) {
  const c = comps.find((x) => x.getState_Designator() === des);
  const fp = c.getState_Footprint();
  out[des] = {
    fpKeys: Object.keys(fp),
    fp: (function () { try { return JSON.parse(JSON.stringify(fp)); } catch (e) { return String(fp); } })(),
  };
}
return out;
