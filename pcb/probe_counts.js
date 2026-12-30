const lines = await eda.pcb_PrimitiveLine.getAll();
const vias = await eda.pcb_PrimitiveVia.getAll();
const bbox = (arr, getx, gety) => {
  let x1 = 1e9, y1 = 1e9, x2 = -1e9, y2 = -1e9;
  for (const o of arr) {
    const x = getx(o), y = gety(o);
    x1 = Math.min(x1, x); x2 = Math.max(x2, x);
    y1 = Math.min(y1, y); y2 = Math.max(y2, y);
  }
  return arr.length ? [Math.round(x1), Math.round(y1), Math.round(x2), Math.round(y2)] : null;
};
return {
  lines: lines.length,
  lineBBox: bbox(lines, (l) => Math.min(l.getState_StartX(), l.getState_EndX()), (l) => Math.min(l.getState_StartY(), l.getState_EndY())),
  vias: vias.length,
  viaBBox: bbox(vias, (v) => v.getState_X(), (v) => v.getState_Y()),
  viaSample: vias.slice(0, 3).map((v) => [v.getState_Net(), Math.round(v.getState_X()), Math.round(v.getState_Y()), v.getState_Diameter()]),
};
