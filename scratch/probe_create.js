// 找"新建 PCB 文档"的 API：为了绕开与另一个写者的互相覆盖，我需要一块自己的板。
const out = {};
for (const g of ["dmt_Project", "dmt_Folder", "dmt_Document", "dmt_Library", "dmt_EditorControl", "pcb_Document"]) {
  const o = eda[g];
  if (!o) { out[g] = "missing"; continue; }
  const ks = [];
  for (const k of Object.getOwnPropertyNames(Object.getPrototypeOf(o) || {})) {
    if (/create|add|new|copy|duplicate|import/i.test(k)) ks.push(k);
  }
  out[g] = ks;
}
return out;
