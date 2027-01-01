// pcb_stats_v4b.js —— 在 v4 基础上支持「仅原理图」工程：有 PCB 走 v4 逻辑，无 PCB 则抓原理图网表
const j = (o) => JSON.parse(JSON.stringify(o || "{}"));
const info = j(await eda.dmt_Project.getCurrentProjectInfo());
const boards = (info.data || []).filter(function (b) { return b && b.pcb && b.pcb.uuid; });

async function openDoc(uuid, budget) {
  const tab = await eda.dmt_EditorControl.openDocument(uuid);
  if (!tab) throw new Error("no-tab");
  await eda.dmt_EditorControl.activateDocument(tab);
  await eda.dmt_EditorControl.waitForDocumentReady(tab, budget || 8000);
  return tab;
}

if (!boards.length) {
  // 仅原理图：抓网表（pages 从各 board 的 schematic 取）
  const schBoards = (info.data || []).filter(function (b) { return b && b.schematic && b.schematic.uuid; });
  let net = null, err = null, pagesTried = 0;
  try {
    for (const b of schBoards.slice(0, 4)) {
      const pages = (b.schematic && b.schematic.page) || [];
      for (const p of pages.slice(0, 12)) { await openDoc(p.uuid, 6000); pagesTried++; }
    }
    const raw = await eda.sch_Netlist.getNetlist();
    const nl = (typeof raw === "string") ? JSON.parse((raw || "").trim() || "{}") : j(raw);
    if (nl && nl.components) {
      const nets = nl.nets || nl.netlist || null;
      net = {
        components: Object.keys(nl.components).length,
        nets: nets ? (Array.isArray(nets) ? nets.length : Object.keys(nets).length) : null,
        bytes: JSON.stringify(nl).length,
        version: nl.version || null
      };
      try {
        const list = Array.isArray(nets) ? nets : Object.values(nets || {});
        let powerNets = 0, single = 0;
        for (const n of list) {
          const nm = String((n && (n.name || n.netName)) || "");
          const nodes = (n && (n.nodes || n.pins)) || [];
          if (/^(VCC|VDD|GND|AGND|DGND|\+?3V3|\+?5V|\+?12V|VBUS|VBAT)/i.test(nm)) powerNets++;
          if (nodes.length === 1) single++;
        }
        net.power_nets = powerNets; net.single_pin_nets = single;
      } catch (e) { }
    }
  } catch (e) { err = String(e).slice(0, 120); }
  return { stage: "no_pcb", boards: (info.data || []).length, sch_only: true, pages_tried: pagesTried, net: net, err_sch: err };
}

// 优先选「同时有原理图」的板
let target = boards[0];
for (const b of boards) { if (!target.schematic && b.schematic) target = b; }
const pcbU = target.pcb.uuid;
const schU = target.schematic ? target.schematic.uuid : null;
const schPages = target.schematic && target.schematic.page ? target.schematic.page.length : 0;

const gv = function (o, m, d) { try { const f = o[m]; return typeof f === "function" ? f.call(o) : (o[m] !== undefined ? o[m] : d); } catch (e) { return d; } };

async function pcbStats() {
  const A = async function (fn) { try { const r = await fn(); return Array.isArray(r) ? r : (r && Array.isArray(r.items) ? r.items : []); } catch (e) { return []; } };
  const lines = await A(function () { return eda.pcb_PrimitiveLine.getAll(); });
  const vias = await A(function () { return eda.pcb_PrimitiveVia.getAll(); });
  const comps = await A(function () { return eda.pcb_PrimitiveComponent.getAll(); });
  const pads = await A(function () { return eda.pcb_PrimitivePad.getAll(); });
  const pours = await A(function () { return eda.pcb_PrimitivePour.getAll(); });
  const poured = await A(function () { return eda.pcb_PrimitivePoured.getAll(); });
  let totalLen = 0, angOk = 0, angBad = 0;
  const segs = [], widths = [], byLayer = {}, xs = [], ys = [];
  for (const l of lines) {
    const x0 = +gv(l, "getState_StartX", 0), y0 = +gv(l, "getState_StartY", 0);
    const x1 = +gv(l, "getState_EndX", 0), y1 = +gv(l, "getState_EndY", 0);
    const w = +gv(l, "getState_LineWidth", 0), lay = gv(l, "getState_Layer", null);
    const L = Math.hypot(x1 - x0, y1 - y0);
    totalLen += L; if (L > 0) segs.push(L);
    let r = Math.atan2(y1 - y0, x1 - x0) * 180 / Math.PI; r = (r % 360 + 360) % 360;
    let good = false; const ks = [0, 45, 90, 135, 180, 225, 270, 315];
    for (let i = 0; i < ks.length; i++) { const d = ((r - ks[i] + 180) % 360 + 360) % 360 - 180; if (Math.abs(d) <= 3) { good = true; break; } }
    if (good) angOk++; else angBad++;
    if (w) widths.push(w);
    byLayer[String(lay)] = (byLayer[String(lay)] || 0) + L;
    xs.push(x0, x1); ys.push(y0, y1);
  }
  for (const v of vias) { xs.push(+gv(v, "getState_X", 0)); ys.push(+gv(v, "getState_Y", 0)); }
  segs.sort(function (p, q) { return p - q; });
  widths.sort(function (p, q) { return p - q; });
  const qq = function (a, p) { return a.length ? +a[Math.min(a.length - 1, Math.round(p * (a.length - 1)))].toFixed(2) : null; };
  let bbox = null;
  if (xs.length) bbox = [Math.min.apply(null, xs), Math.min.apply(null, ys), Math.max.apply(null, xs), Math.max.apply(null, ys)];
  const lenBy = [];
  for (const k of Object.keys(byLayer)) lenBy.push([k, Math.round(byLayer[k])]);
  lenBy.sort(function (p, q) { return q[1] - p[1]; });
  let copper = null;
  try { const cl = await eda.pcb_Layer.getTheNumberOfCopperLayers(); copper = (typeof cl === "number") ? cl : (cl && cl.value !== undefined ? cl.value : (cl && cl.data !== undefined ? cl.data : null)); } catch (e) { copper = "ERR"; }
  let stackup = null;
  try { stackup = JSON.stringify(await eda.pcb_Layer.getStackup()).slice(0, 260); } catch (e) { stackup = null; }
  return {
    tracks: lines.length, vias: vias.length, components: comps.length, pads: pads.length,
    pours: pours.length, poured: poured.length, copper_layers: copper, stackup: stackup,
    total_len_mil: Math.round(totalLen),
    angle_ok_ratio: (angOk + angBad) ? +(angOk / (angOk + angBad)).toFixed(4) : null,
    angle_bad: angBad, seg_p50: qq(segs, .5),
    seg_avg: segs.length ? +(segs.reduce(function (s, x) { return s + x; }, 0) / segs.length).toFixed(1) : null,
    w_p10: qq(widths, .1), w_p50: qq(widths, .5), w_p90: qq(widths, .9),
    len_by_layer: lenBy.slice(0, 8), bbox: bbox
  };
}

let stats = null, err1 = null;
try { await openDoc(pcbU, 10000); stats = await pcbStats(); } catch (e) { err1 = String(e).slice(0, 80); }

let net = null, err2 = null;
const pages = (target.schematic && target.schematic.page) || [];
if (pages.length) {
  try {
    for (const p of pages.slice(0, 12)) { await openDoc(p.uuid, 6000); }
    const raw = await eda.sch_Netlist.getNetlist();
    const nl = (typeof raw === "string") ? JSON.parse((raw || "").trim() || "{}") : j(raw);
    if (nl && nl.components) {
      const nets = nl.nets || nl.netlist || null;
      net = {
        components: Object.keys(nl.components).length,
        nets: nets ? (Array.isArray(nets) ? nets.length : Object.keys(nets).length) : null,
        bytes: JSON.stringify(nl).length, version: nl.version || null
      };
      try {
        const list = Array.isArray(nets) ? nets : Object.values(nets || {});
        let powerNets = 0, single = 0;
        for (const n of list) {
          const nm = String((n && (n.name || n.netName)) || "");
          const nodes = (n && (n.nodes || n.pins)) || [];
          if (/^(VCC|VDD|GND|AGND|DGND|\+?3V3|\+?5V|\+?12V|VBUS|VBAT)/i.test(nm)) powerNets++;
          if (nodes.length === 1) single++;
        }
        net.power_nets = powerNets; net.single_pin_nets = single; net.sch_pages = schPages;
      } catch (e) { }
    }
  } catch (e) { err2 = String(e).slice(0, 80); }
}

return { picked: pcbU, board: target.name, sch_uuid: schU, boards: boards.length, stats: stats, net: net, err_pcb: err1, err_sch: err2 };
