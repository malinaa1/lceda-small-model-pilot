const a = __CLI__.args || {};

function tryNum(obj, keys) {
  for (const k of keys) {
    try {
      const v = obj[k] && obj[k]();
      if (typeof v === "number" && Number.isFinite(v)) return v;
    } catch (e) { /* ignore */ }
  }
  return null;
}

const comps = await eda.pcb_PrimitiveComponent.getAll();
const cout = [];
for (const c of comps) {
  const pads = [];
  for (const p of (await c.getAllPins()) || []) {
    // getState_Pad() = ["RECT", w, h, rot] —— 真实焊盘尺寸，别再拿 30x30 方框糊了
    let pw = null, ph = null, pshape = null;
    try {
      const sp = p.getState_Pad();
      if (Array.isArray(sp) && sp.length >= 3) {
        pshape = sp[0];
        pw = sp[1];
        ph = sp[2];
        // 多层通孔焊盘 w 偶发以 mm 返回（如 2.4mm=94.5mil、1.524mm=60mil），统一归一为 mil
        if (typeof pw === 'number' && pw > 0 && pw < 5) pw = +(pw * 39.37007874).toFixed(2);
      }
    } catch (e) { /* ignore */ }
    pads.push({
      id: p.primitiveId || null,   // 焊盘 primitiveId = 器件Id + 十六进制序号，DRC 的 obj1 就是它
      num: p.getState_PadNumber ? p.getState_PadNumber() : null,
      net: p.getState_Net(),
      x: p.getState_X(),
      y: p.getState_Y(),
      layer: p.getState_Layer ? p.getState_Layer() : null,
      w: pw, h: ph, shape: pshape,
      rot: p.getState_Rotation ? p.getState_Rotation() : 0,
      hole: (function () {
        try {
          const h = p.getState_Hole && p.getState_Hole();
          if (!h) return null;
          return Array.isArray(h) ? { raw: h, d: h[0].d, dia: h[1], len: h.length > 2 ? h[2] : null } : h;
        } catch (e) { return null; }
      })(),
    });
  }
  cout.push({
    designator: c.getState_Designator(),
    id: c.getState_PrimitiveId ? c.getState_PrimitiveId() : null,
    footprint: c.getState_Footprint().name,
    x: c.getState_X(),
    y: c.getState_Y(),
    rotation: c.getState_Rotation(),
    layer: c.getState_Layer(),
    supplierId: c.getState_SupplierId(),
    pads,
  });
}

const lines = await eda.pcb_PrimitiveLine.getAll();
const lout = lines.map((l) => ({
  net: l.getState_Net(),
  layer: l.getState_Layer(),
  w: l.getState_LineWidth(),
  x1: l.getState_StartX(), y1: l.getState_StartY(),
  x2: l.getState_EndX(), y2: l.getState_EndY(),
}));

const vias = await eda.pcb_PrimitiveVia.getAll();
const vout = vias.map((v) => ({
  net: v.getState_Net(), x: v.getState_X(), y: v.getState_Y(),
  d: v.getState_Diameter(), hole: v.getState_HoleDiameter(),
}));

const polys = await eda.pcb_PrimitivePolyline.getAll();
const out = polys.filter((p) => p.getState_Layer() === 11).map((p) => ({
  layer: p.getState_Layer(), w: p.getState_LineWidth(),
  src: (function () { try { return p.getState_Polygon().getSource(); } catch (e) { return null; } })(),
}));

const doc = await eda.pcb_Document.getCurrentDocumentInfo ? null : null;
return { components: cout, tracks: lout, vias: vout, outline: out, units: "mil" };
