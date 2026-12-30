const comps = await eda.pcb_PrimitiveComponent.getAll();
const out = {};
for (const c of comps) {
  const d = await c.getState_Designator();
  if (d === "BT1") {
    await c.setState_Y(875);
    out.moved = true;
  }
}
try { await eda.pcb_Document.save(); out.saved = "ok"; } catch (e) { out.saved = String(e).slice(0, 60); }
return JSON.stringify(out);