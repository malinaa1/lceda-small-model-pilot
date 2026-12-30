const res = {};
try {
  const poly = eda.pcb_MathPolygon.createPolygon(["R", 0, -1650, 3300, -50, 0, 0]);
  res.polySrc = poly.getSource();
  const pl = await eda.pcb_PrimitivePolyline.create("", 11, poly, 5, false);
  res.created = !!pl;
  res.id = pl && pl.getState_PrimitiveId ? pl.getState_PrimitiveId() : null;
  try {
    res.srcAfter = pl.getState_Polygon().getSource();
  } catch (e) { res.srcErr = String(e && e.message || e); }
} catch (e) {
  res.err = String(e && e.message || e);
  res.stack = String(e && e.stack || "").slice(0, 400);
}
return res;
