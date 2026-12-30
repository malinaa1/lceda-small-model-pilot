// 上一个版本 getTabsBySplitScreenId 返回 {} —— 大概率是返回 Promise，必须 await。
// 这里把所有文档类 API 都用 await 再试一遍，拿到"工程里有哪些 PCB、当前哪块活动"。
const out = { splits: [], probes: {} };
async function s(fn, label) {
  try {
    const v = await fn();
    out.probes[label] = (typeof v === "string") ? v.slice(0, 300) : v;
  } catch (e) { out.probes[label] = "err:" + e.message; }
}
await s(() => eda.dmt_EditorControl.getSplitScreenIds(), "splitIds");
await s(() => eda.dmt_EditorControl.getTabsBySplitScreenId(0), "tabs0");
await s(() => eda.dmt_EditorControl.getTabsBySplitScreenId(1), "tabs1");
await s(() => eda.pcb_Document.getCurrentDocumentInfo(), "pcbDocInfo");
await s(() => eda.dmt_EditorControl.getCurrentTabInfo(), "curTab");
await s(() => eda.dmt_EditorControl.getDocumentReadyState(), "ready");
return out;
