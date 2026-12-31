const j = (o) => JSON.parse(JSON.stringify(o || null));
const out = {};
const info = j(await eda.dmt_Project.getCurrentProjectInfo());
out.name = info.friendlyName || info.name;
const boards = (info.data || []).filter(function (b) { return b && b.pcb && b.pcb.uuid; });
out.boards = boards.length;
if (boards.length) {
  const pcbU = boards[0].pcb.uuid;
  const tab = await eda.dmt_EditorControl.openDocument(pcbU);
  await eda.dmt_EditorControl.activateDocument(tab);
  await eda.dmt_EditorControl.waitForDocumentReady(tab, 10000);
  out.tab = tab;
  await new Promise(r => setTimeout(r, 800));
  try {
    const layers = await eda.pcb_Layer.getAllLayers();
    const arr = j(layers) || [];
    out.n = arr.length;
    out.layers = arr.map(function (l) { return { id: l.id, name: l.name, type: l.layerType, status: l.layerStatus }; });
  } catch (e) { out.layersErr = String(e && e.message || e); }
  try { out.zoom = await eda.pcb_Document.zoomToBoardOutline(); } catch (e) { out.zoomErr = String(e && e.message || e); }
  try {
    const img = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
    out.img = img ? { isBlob: img instanceof Blob, size: img.size, type: img.type } : null;
    out.imgErr = null;
  } catch (e) { out.imgErr = String(e && e.message || e); }
}
return out;
