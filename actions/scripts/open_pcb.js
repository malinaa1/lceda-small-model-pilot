const a = __CLI__.args || {};
const tabId = await eda.dmt_EditorControl.openDocument(a.document_uuid);
if (!tabId) throw new Error("打开 PCB 失败");
const activated = await eda.dmt_EditorControl.activateDocument(tabId);
const ready = await eda.dmt_EditorControl.waitForDocumentReady(tabId, 30000);
return { tabId, activated, ready };

