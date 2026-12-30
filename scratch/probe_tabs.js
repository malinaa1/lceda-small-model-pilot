// 列出所有标签页（split screen 0/1），看清工程里到底开了几块 PCB、当前活动的是哪块。
const out = { splits: [], active: null };
const sids = (function () {
  try { const r = eda.dmt_EditorControl.getSplitScreenIds && eda.dmt_EditorControl.getSplitScreenIds(); return Array.isArray(r) ? r : [0, 1]; }
  catch (e) { return [0, 1]; }
})();
out.sids = sids;
for (const s of sids) {
  let tabs = null;
  try { tabs = eda.dmt_EditorControl.getTabsBySplitScreenId(s); } catch (e) { tabs = "err:" + e.message; }
  out.splits.push({ split: s, tabs });
}
try { out.active = eda.dmt_EditorControl.getCurrentTabInfo && eda.dmt_EditorControl.getCurrentTabInfo(); } catch (e) { out.activeErr = String(e.message); }
return out;
