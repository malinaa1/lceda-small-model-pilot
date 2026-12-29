// 服务端自用：把 PCB 清空（器件/走线/折线/过孔），保证 import_netlist 能从零重建。
// 不进 tools.json —— 模型不该也不能自己清板。
const report = { components: 0, lines: 0, polylines: 0, vias: 0 };

const comps = (await eda.pcb_PrimitiveComponent.getAll()) || [];
const cids = comps.map((c) => c.getState_PrimitiveId()).filter(Boolean);
if (cids.length) {
  await eda.pcb_PrimitiveComponent.delete(cids);
  report.components = cids.length;
}

const lines = (await eda.pcb_PrimitiveLine.getAll()) || [];
const lids = lines.map((l) => l.getState_PrimitiveId()).filter(Boolean);
if (lids.length) {
  await eda.pcb_PrimitiveLine.delete(lids);
  report.lines = lids.length;
}

const polys = (await eda.pcb_PrimitivePolyline.getAll()) || [];
const pids = polys.map((p) => p.getState_PrimitiveId()).filter(Boolean);
if (pids.length) {
  await eda.pcb_PrimitivePolyline.delete(pids);
  report.polylines = pids.length;
}

const vias = (await eda.pcb_PrimitiveVia.getAll()) || [];
const vids = vias.map((v) => v.getState_PrimitiveId()).filter(Boolean);
if (vids.length) {
  await eda.pcb_PrimitiveVia.delete(vids);
  report.vias = vids.length;
}

return report;
