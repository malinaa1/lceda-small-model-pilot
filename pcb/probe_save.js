// 找"保存文档"的 API（这轮踩坑：没保存，文档一重载就回到云端旧版）
const out = {};
const probes = {
  pcb_Document: eda.pcb_Document,
  dmt_EditorControl: eda.dmt_EditorControl,
  dmt_Project: eda.dmt_Project,
  dmt_Save: eda.dmt_Save,
};
for (const k of Object.keys(probes)) {
  const o = probes[k];
  if (!o) { out[k] = "missing"; continue; }
  const names = [];
  let p = o;
  while (p && p !== Object.prototype) {
    for (const n of Object.getOwnPropertyNames(p)) {
      if (typeof o[n] === "function" && /save|Save|persist|commit|sync/i.test(n)) names.push(n);
    }
    p = Object.getPrototypeOf(p);
  }
  out[k] = [...new Set(names)];
}
return out;
