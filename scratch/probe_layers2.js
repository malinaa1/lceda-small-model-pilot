const j = (o) => JSON.parse(JSON.stringify(o || null));
const info = j(await eda.dmt_Project.getCurrentProjectInfo());
const out = { name: info.friendlyName || info.name, boards: [] };
for (const b of (info.data || [])) out.boards.push({ name: b.name, pcb: b.pcb && b.pcb.uuid, sch: !!b.schematic });
const boards = (info.data || []).filter(function (b) { return b && b.pcb && b.pcb.uuid; });
if (boards.length) {
  let target = boards[0];
  for (const b of boards) { if (!target.schematic && b.schematic) target = b; }
  out.target = target.name; out.pcbU = target.pcb.uuid;
  const tab = await eda.dmt_EditorControl.openDocument(target.pcb.uuid);
  await eda.dmt_EditorControl.activateDocument(tab);
  await eda.dmt_EditorControl.waitForDocumentReady(tab, 12000);
  await new Promise(r => setTimeout(r, 1200));
  const layers = j(await eda.pcb_Layer.getAllLayers()) || [];
  out.n = layers.length;
  out.first = layers.slice(0, 22).map(function (l) { return [l.id, l.name, l.layerType, l.layerStatus]; });
  out.activeNames = layers.filter(function (l) { return l.layerStatus === 1; }).map(function (l) { return l.id + ":" + l.name; }).slice(0, 30);
  try { const n = await eda.pcb_Layer.getTheNumberOfCopperLayers(); out.copper = (typeof n === "number") ? n : j(n); } catch (e) { out.copperErr = String(e); }
}
return out;
