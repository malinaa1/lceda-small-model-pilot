// export_assets.js —— 给当前已打开的专业版工程导出「铜层截图 PNG」+「网表实体」
// args: { out_dir: "D:/.../assets/<uuid>", uuid: "..." }
const args = (typeof __CLI__ !== "undefined" && __CLI__ && __CLI__.args) ? __CLI__.args : {};
const OUT = (args && args.out_dir) ? args.out_dir : "";
const UUID = (args && args.uuid) ? args.uuid : "";
const j = (o) => JSON.parse(JSON.stringify(o || null));
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const res = { uuid: UUID, out: OUT, layers: [], net: null, err: null, errs: [] };
if (!OUT) return { err: "no out_dir" };

const info = j(await eda.dmt_Project.getCurrentProjectInfo());
res.name = info.friendlyName || info.name;
const boards = (info.data || []).filter(function (b) { return b && b.pcb && b.pcb.uuid; });
let target = null;
if (boards.length) { target = boards[0]; for (const b of boards) { if (!target.schematic && b.schematic) target = b; } }
const schTarget = target || (info.data || []).find(function (b) { return b && b.schematic && b.schematic.uuid; });
if (target) { res.board = target.name; }
const pcbU = target ? target.pcb.uuid : null;

async function openDoc(uuid, budget) {
  const tab = await eda.dmt_EditorControl.openDocument(uuid);
  if (!tab) throw new Error("no-tab");
  await eda.dmt_EditorControl.activateDocument(tab);
  await eda.dmt_EditorControl.waitForDocumentReady(tab, budget || 10000);
  return tab;
}

// ---------- 1) 铜层截图 ----------
if (pcbU) try {
  const tab = await openDoc(pcbU, 12000);
  await sleep(800);
  try { await eda.pcb_Document.zoomToBoardOutline(); } catch (e) { res.errs.push("zoom:" + String(e && e.message || e).slice(0, 60)); }
  await sleep(1000);
  const layers = j(await eda.pcb_Layer.getAllLayers()) || [];
  const byId = {};
  for (const l of layers) byId[l.id] = l;
  let cnt = null;
  try { const n = await eda.pcb_Layer.getTheNumberOfCopperLayers(); cnt = (typeof n === "number") ? n : (n && n.value !== undefined ? n.value : (n && n.data !== undefined ? n.data : null)); } catch (e) { res.errs.push("copperCnt:" + String(e && e.message || e).slice(0, 60)); }
  const ids = [1, 2];
  if (cnt && cnt > 2) { for (let k = 0; k < cnt - 2; k++) ids.push(15 + k); }
  const copper = [];
  for (const id of ids) {
    copper.push({ id: id, name: (byId[id] && byId[id].name) ? byId[id].name : ("L" + id) });
  }
  res.copper = copper.map(function (l) { return [l.id, l.name]; });
  res.copperCnt = cnt;
  for (const l of copper) {
    try {
      await eda.pcb_Layer.setLayerVisible(l.id, true); // 只显示该层
      await sleep(700);
      const img = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
      if (!img || !img.size) { res.errs.push("empty:" + l.name); continue; }
      const safe = String(l.name).replace(/[^A-Za-z0-9]+/g, "_");
      const path = OUT + "/L" + l.id + "_" + safe + ".png";
      const ok = await eda.sys_FileSystem.saveFileToFileSystem(path, img);
      res.layers.push({ id: l.id, name: l.name, bytes: img.size, path: path, saved: ok });
    } catch (e) { res.errs.push(String(l.name) + ":" + String(e && e.message || e).slice(0, 80)); }
  }
  try { await eda.pcb_Layer.setLayerVisible(); } catch (e) { }
} catch (e) {
  res.errs.push("pcb:" + String(e && e.message || e).slice(0, 100));
}

// ---------- 2) 网表实体 ----------
try {
  const pages = (schTarget && schTarget.schematic && schTarget.schematic.page) || [];
  if (!pages.length) { res.errs.push("no_sch_pages"); }
  else {
    for (const p of pages.slice(0, 12)) { await openDoc(p.uuid, 8000); }
    await sleep(500);
    const raw = await eda.sch_Netlist.getNetlist(); // 默认 JLCEDA JSON: components[].pins
    const txt = (typeof raw === "string") ? raw : JSON.stringify(raw);
    if (txt && txt.length > 20) {
      const b1 = new Blob([txt], { type: "application/json" });
      await eda.sys_FileSystem.saveFileToFileSystem(OUT + "/netlist_jlceda.json", b1);
      let comps = null, pins = 0;
      try { const o = JSON.parse(txt); comps = o.components ? (Array.isArray(o.components) ? o.components.length : Object.keys(o.components).length) : null;
            if (o.components) { const arr = Array.isArray(o.components) ? o.components : Object.values(o.components); for (const c of arr) { const ps = c.pins || c.pin || []; pins += Array.isArray(ps) ? ps.length : (ps ? Object.keys(ps).length : 0); } } } catch (e) { }
      res.net = { bytes: txt.length, comps: comps, pins: pins };
    } else { res.errs.push("netlist_empty"); }
    try {
      const raw2 = await eda.sch_Netlist.getNetlist("Protel2");
      const txt2 = (typeof raw2 === "string") ? raw2 : JSON.stringify(raw2);
      if (txt2 && txt2.length > 20) {
        const b2 = new Blob([txt2], { type: "text/plain" });
        await eda.sys_FileSystem.saveFileToFileSystem(OUT + "/netlist_protel2.txt", b2);
        res.net = res.net || {};
        res.net.protel_bytes = txt2.length;
        const m = txt2.match(/\(/g);
        res.net.protel_lparen = m ? m.length : 0;
      }
    } catch (e) { res.errs.push("protel:" + String(e && e.message || e).slice(0, 60)); }
  }
} catch (e) {
  res.errs.push("net:" + String(e && e.message || e).slice(0, 100));
}
return res;
