// 删掉重复的旧铺铜（POUR1/POUR2，优先级 1），保留 GND_TOP/GND_BOT（优先级 0）
await eda.pcb_PrimitivePour.delete(['90c7d7235159c30c', '74eb55e3b6bf0639']);
// 剩下的两块再各重建一次，确保填充与新边框一致
const left = await eda.pcb_PrimitivePour.getAll();
const rebuilt = [];
for (const p of left) {
  try { await p.rebuildCopperRegion(); rebuilt.push({ id: p.getState_PrimitiveId(), name: p.getState_PourName(), ok: true }); }
  catch (e) { rebuilt.push({ id: p.getState_PrimitiveId(), name: p.getState_PourName(), err: String(e).slice(0, 120) }); }
}
await eda.pcb_Document.save();
return { total: left.length, rebuilt };
