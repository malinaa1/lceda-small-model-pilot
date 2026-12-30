(async () => {
  const out = {ok: false};
  try {
    const doc = await eda.dmt_EditorControl.getCurrentDocument();
    const polys = await doc.getState_Polygon ? null : null;
    // 板框层 11 的所有多边形
    const list = [];
    const all = pcb_PrimitivePolygon ? pcb_PrimitivePolygon.getAll() : [];
    for (const p of all) {
      const layer = p.getState_Layer ? p.getState_Layer() : null;
      const src = p.getState_Polygon ? p.getState_Polygon().getSource() : null;
      list.push({layer, src});
    }
    out.all = list;
  } catch (e) { out.err1 = String(e && e.message || e); }

  try {
    // 文档级的板框返回值
    const doc = await eda.dmt_EditorControl.getCurrentDocument();
    out.board = doc.getState_BoardSize ? doc.getState_BoardSize() : 'no getState_BoardSize';
    const names = ['getState_BoardSize','getState_BoardOutline','getState_Board','getState_PcbSize'];
    out.probe = names.map(n => [n, typeof doc[n]]);
  } catch (e) { out.err2 = String(e && e.message || e); }

  return out;
})()
