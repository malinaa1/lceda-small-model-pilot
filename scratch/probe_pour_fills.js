// 核查两块铺铜的实际填充区域数量与面积（面积单位 mil^2）
const all = await eda.pcb_PrimitivePour.getAll();
const out = [];
for (const p of all) {
  const row = { id: p.getState_PrimitiveId(), layer: p.getState_Layer(), name: p.getState_PourName() };
  try {
    const cr = p.getCopperRegion();
    const fills = cr && cr.getState_PourFills ? cr.getState_PourFills() : null;
    row.fillCount = fills ? fills.length : null;
    if (fills && fills.length) {
      let area = 0;
      for (const f of fills) {
        try {
          const pg = f.getState_ComplexPolygon ? f.getState_ComplexPolygon() : null;
          if (pg && pg.getArea) area += Math.abs(pg.getArea());
        } catch (e) { /* ignore */ }
      }
      row.areaSum = Math.round(area);
    }
  } catch (e) {
    row.err = String(e).slice(0, 120);
  }
  out.push(row);
}
return out;
