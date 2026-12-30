const out = {polygons: [], boardKeys: []};
try {
  const pgs = await eda.pcb_PrimitivePolygon.getAll();
  out.pgTotal = pgs.length;
  for (const p of pgs) {
    const layer = p.getState_Layer();
    if (layer !== 11) continue;
    let src = null;
    try { src = p.getState_Polygon().getSource(); } catch (e) { src = 'ERR:' + e.message; }
    out.polygons.push({id: p.getState_PrimitiveId(), layer, src});
  }
} catch (e) { out.errPg = String(e && e.message); }
try {
  const doc = await eda.dmt_EditorControl.getCurrentDocument();
  const probe = {};
  for (const n of ['getState_BoardSize','getState_BoardOutline','getState_PcbSize','getState_Board']) probe[n] = typeof doc[n];
  out.boardKeys = probe;
  if (typeof doc.getState_BoardSize === 'function') out.boardSize = doc.getState_BoardSize();
} catch (e) { out.errDoc = String(e && e.message); }
return out;
