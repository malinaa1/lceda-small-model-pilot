const a = __CLI__.args || {};
const tabId = await eda.dmt_EditorControl.openDocument(a.document_uuid);
if (!tabId) throw new Error("打开原理图失败");
const activated = await eda.dmt_EditorControl.activateDocument(tabId);
// 实测（2026-12-30）：新会话冷启动时原理图渲染很慢，waitForDocumentReady 30s 不够，
// 返回 ready:false 后紧接着 place_symbol 会报「放置未完成（可能处于只读模式）」。
// 上限放到 90s：必须小于 executor.invoke 的 120s 预算，否则整条 invoke 会 REQUEST_TIMEOUT。
const ready = await eda.dmt_EditorControl.waitForDocumentReady(tabId, 90000);
return { tabId, activated, ready };

