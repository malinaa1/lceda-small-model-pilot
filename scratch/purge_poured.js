// 关键怀疑：删 POUR 边框不会删掉 IPCB_PrimitivePoured（填充图元），残留的填充会漂在错误位置
const out = { probe: {}, before: null, afterDelete: null, rebuilt: [] };

out.probe.pouredGetAll = typeof (eda.pcb_PrimitivePoured && eda.pcb_PrimitivePoured.getAll);

if (typeof (eda.pcb_PrimitivePoured && eda.pcb_PrimitivePoured.getAll) === 'function') {
  const fills = await eda.pcb_PrimitivePoured.getAll();
  out.before = fills.map((f) => ({ id: f.getState_PrimitiveId(), layer: f.getState_Layer(), pourId: f.getState_PourPrimitiveId() }));
  if (fills.length) await eda.pcb_PrimitivePoured.delete(fills.map((f) => f.getState_PrimitiveId()));
  const left = await eda.pcb_PrimitivePoured.getAll();
  out.afterDelete = left.length;
}

// 再让剩下的两块边框各重建一次填充
const pours = await eda.pcb_PrimitivePour.getAll();
for (const p of pours) {
  try { await p.rebuildCopperRegion(); out.rebuilt.push({ id: p.getState_PrimitiveId(), name: p.getState_PourName(), ok: true }); }
  catch (e) { out.rebuilt.push({ id: p.getState_PrimitiveId(), err: String(e).slice(0, 120) }); }
}
const refills = await eda.pcb_PrimitivePoured.getAll();
out.fillsAfter = refills.map((f) => ({ layer: f.getState_Layer(), pourId: f.getState_PourPrimitiveId() }));

await eda.pcb_Document.save();
return out;
