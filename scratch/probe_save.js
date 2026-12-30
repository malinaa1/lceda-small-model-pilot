// 探保存/持久化 API：刚才的教训是——只改内存的话，文档一旦重新从云端加载，
// 布局和铜全没了（实测 tracks 349 → 0，器件回到原始位置）。落板后必须显式保存。
const groups = ["pcb_Document", "dmt_EditorControl", "dmt_Project", "dmt_Workspace"];
const out = {};
for (const g of groups) {
  const o = eda[g];
  if (!o) { out[g] = "missing"; continue; }
  const ks = [];
  for (const k of Object.getOwnPropertyNames(Object.getPrototypeOf(o) || {})) {
    if (/save|Save|export|write|commit|sync|dirty|flush/i.test(k)) ks.push(k);
  }
  for (const k of Object.getOwnPropertyNames(o || {})) {
    if (/save|Save|export|write|commit|sync|dirty|flush/i.test(k)) ks.push("own:" + k);
  }
  out[g] = ks;
}
// 顺便看当前文档名（getCurrentDocumentInfo 返回 null，换个入口）
try {
  out.docName = eda.dmt_EditorControl.getCurrentDocumentName ? eda.dmt_EditorControl.getCurrentDocumentName() : null;
} catch (e) { out.docNameErr = String(e.message); }
try {
  out.activeProject = eda.dmt_Project.getActiveProject ? eda.dmt_Project.getActiveProject() : null;
} catch (e) { out.activeErr = String(e.message); }
return out;
