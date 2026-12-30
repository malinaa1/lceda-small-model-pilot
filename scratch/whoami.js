// 认人：当前打开的是哪个工程、哪块板、有没有铜。每次落铜/DRC 前先跑这个，
// 避免像刚才那样在"另一块板"上量 DRC（tracks=0 的板给出 69 条违例，结论全废）。
const out = {};
try {
  const d = eda.pcb_Document.getCurrentDocumentInfo ? eda.pcb_Document.getCurrentDocumentInfo() : null;
  const v = typeof d === "string" ? JSON.parse(d) : d;
  out.doc = v;
} catch (e) { out.docErr = String(e.message); }
try {
  const info = eda.dmt_Project.getCurrentProjectInfo ? eda.dmt_Project.getCurrentProjectInfo() : null;
  out.project = info;
} catch (e) { out.projErr = String(e.message); }
const comps = await eda.pcb_PrimitiveComponent.getAll();
const lines = await eda.pcb_PrimitiveLine.getAll();
const pol = await eda.pcb_PrimitivePolyline.getAll();
out.comps = comps.length;
out.refs = comps.map((c) => c.getState_Designator()).sort();
out.first = comps.slice(0, 3).map((c) => ({ ref: c.getState_Designator(), x: c.getState_X(), y: c.getState_Y(), rot: c.getState_Rotation() }));
out.lines = lines.length;
out.outline = pol.filter((p) => p.getState_Layer() === 11).map((p) => {
  try { return p.getState_Polygon().getSource(); } catch (e) { return null; }
});
return out;
