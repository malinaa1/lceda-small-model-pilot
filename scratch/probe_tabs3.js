// splitScreenId 必须是"非空字符串"（上一轮传数字 0/1 直接报错），而且
// getDocumentReadyState() 现在返回 "notLoaded" —— 说明编辑器当前没有把文档真正加载起来，
// 这正是同一块板在多次调用间状态乱跳的根源。先把这一层查清。
const out = { tries: {} };
async function s(label, fn) {
  try { const v = await fn(); out.tries[label] = (typeof v === "string") ? v.slice(0, 400) : v; }
  catch (e) { out.tries[label] = "err:" + e.message; }
}
for (const id of ["0", "1", "split-0", "split1", "left", "right"]) {
  await s("tabs[" + id + "]", () => eda.dmt_EditorControl.getTabsBySplitScreenId(id));
}
await s("ready", () => eda.dmt_EditorControl.getDocumentReadyState());
await s("wait3s", () => eda.dmt_EditorControl.waitForDocumentReady(3000));
await s("ready2", () => eda.dmt_EditorControl.getDocumentReadyState());
return out;
