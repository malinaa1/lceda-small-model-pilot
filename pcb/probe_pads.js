const comps = await eda.pcb_PrimitiveComponent.getAll();
const want = ["C1", "U1", "J1", "BT1"];
const out = {};
for (const c of comps) {
  const des = c.getState_Designator();
  if (!want.includes(des)) continue;
  const pads = await c.getState_Pads();
  const arr = Array.isArray(pads) ? pads : (pads && pads.pads ? pads.pads : []);
  out[des] = {
    n: arr.length,
    first: arr.length ? Object.keys(arr[0]) : null,
    sample: arr.length ? JSON.stringify(arr[0]).slice(0, 400) : null,
  };
  if (arr.length) {
    // 逐字段读一遍，找尺寸信息
    const p = arr[0];
    const fields = {};
    for (const k of Object.keys(p)) {
      const v = p[k];
      fields[k] = typeof v === "object" ? JSON.stringify(v).slice(0, 120) : v;
    }
    out[des].fields = fields;
  }
}
return out;
