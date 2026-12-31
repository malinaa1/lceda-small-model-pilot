const a = __CLI__.args || {};
const segs = a.segments || [];
const vias = a.vias || [];
const width = Number(a.width || 10);
const viaHole = Number(a.viaHole || 12);
const viaDia = Number(a.viaDia || 24);
const created = { lines: 0, vias: 0 };
const errors = [];
const failedLines = [];

try {
  const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
  await eda.dmt_EditorControl.activateDocument(tabId);
} catch (e) {}

for (const s of segs) {
  const [net, layer, x1, y1, x2, y2, w] = s;
  try {
    const line = await eda.pcb_PrimitiveLine.create(net, Number(layer), Number(x1), Number(y1), Number(x2), Number(y2), Number(w || width), false);
    if (line) {
      if (line.done) await line.done();
      created.lines++;
    } else {
      failedLines.push(s);
    }
  } catch (e) {
    failedLines.push(s);
  }
}
for (const v of vias) {
  const [net, layer, x, y] = v;
  try {
    const via = await eda.pcb_PrimitiveVia.create(net, Number(x), Number(y), viaHole, viaDia);
    if (via) {
      if (via.done) await via.done();
      created.vias++;
    } else {
      errors.push({ kind: "via", net, msg: "null via" });
    }
  } catch (e) {
    errors.push({ kind: "via", net, msg: String(e).slice(0, 120) });
  }
}
return { created, failedLines, errors };
