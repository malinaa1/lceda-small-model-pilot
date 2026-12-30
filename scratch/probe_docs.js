// 枚举工程里的文档 / 当前活动文档，并找出"切换文档"的 API。
// 起因：同一块板在多次调用之间出现三种完全不同的状态（4200×3000 无铜 / 4800×3500 349 线 /
// 3300×2400 540 线）——高度怀疑工程里有多块 PCB，getAll() 只反映"当前活动文档"，而活动文档在变。
const out = { groups: {} };
const groups = ["dmt_Project", "dmt_EditorControl", "dmt_Workspace", "dmt_Folder", "pcb_Document"];
for (const g of groups) {
  const o = eda[g];
  if (!o) { out.groups[g] = "missing"; continue; }
  const ks = [];
  for (const k of Object.getOwnPropertyNames(Object.getPrototypeOf(o) || {})) ks.push(k);
  for (const k of Object.getOwnPropertyNames(o || {})) ks.push("own:" + k);
  out.groups[g] = ks;
}
function safe(fn) { try { const v = fn(); return typeof v === "string" ? v.slice(0, 200) : v; } catch (e) { return "err:" + e.message; } }
out.cur1 = safe(() => eda.dmt_EditorControl.getCurrentDocumentInfo && eda.dmt_EditorControl.getCurrentDocumentInfo());
out.cur2 = safe(() => eda.dmt_EditorControl.getCurrentEditorInfo && eda.dmt_EditorControl.getCurrentEditorInfo());
out.cur3 = safe(() => eda.dmt_Project.getCurrentProjectInfo && eda.dmt_Project.getCurrentProjectInfo());
out.tabs = safe(() => eda.dmt_EditorControl.getAllDocumentInfos && eda.dmt_EditorControl.getAllDocumentInfos());
return out;
