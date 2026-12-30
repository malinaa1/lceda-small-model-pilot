// 一次拿到"这块板现在到底是什么样"的全景：器件/坐标/板框/铜按层统计/过孔/DRC 总数。
// 目的：任何结论都必须被"前后两次快照一致"夹住，否则不认。
const comps = await eda.pcb_PrimitiveComponent.getAll();
const refs = comps.map((c) => c.getState_Designator() + "@" + Math.round(c.getState_X()) + "," + Math.round(c.getState_Y()) + "/r" + (c.getState_Rotation() || 0));
const lines = await eda.pcb_PrimitiveLine.getAll();
const byLayer = {};
const byLayerNet = {};
for (const l of lines) {
  const k = l.getState_Layer();
  byLayer[k] = (byLayer[k] || 0) + 1;
  const nk = k + ":" + (l.getState_Net() || "(none)");
  byLayerNet[nk] = (byLayerNet[nk] || 0) + 1;
}
const vias = await eda.pcb_PrimitiveVia.getAll();
const pol = await eda.pcb_PrimitivePolyline.getAll();
const outline = pol.filter((p) => p.getState_Layer() === 11).map((p) => {
  try { return p.getState_Polygon().getSource(); } catch (e) { return null; }
});
const r = await eda.pcb_Drc.checkDetailed();
let o = r; if (typeof r === "string") o = JSON.parse(r);
return {
  nComps: comps.length, refs: refs.sort(),
  outline: outline,
  lines: lines.length, byLayer: byLayer, byLayerNet: byLayerNet,
  vias: vias.length,
  drc: { state: o && o.state, total: o && o.totalCount },
};
