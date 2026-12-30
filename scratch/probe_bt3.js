const out = {};
const pl = await eda.pcb_PrimitivePolyline.getAll();
out.board = JSON.stringify(await pl[0].getState_Polygon());
const comps = await eda.pcb_PrimitiveComponent.getAll();
out.comps = [];
for (const c of comps) {
  const d = await c.getState_Designator();
  if (d === "BT1") {
    out.bt = { d: d, x: await c.getState_X(), y: await c.getState_Y(), rot: await c.getState_Rotation(), layer: await c.getState_Layer() };
    const pads = await c.getAllPins();
    out.btPads = [];
    for (const p of pads) {
      out.btPads.push({ num: await p.getState_PadNumber(), net: await p.getState_Net(), x: await p.getState_X(), y: await p.getState_Y() });
    }
  }
}
if (!out.bt) out.bt = "not found";
return JSON.stringify(out).slice(0, 3000);