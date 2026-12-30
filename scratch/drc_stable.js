// 列出 pcb_Drc 的全部方法，并连测两次 checkDetailed，判断 DRC 结果是否稳定（增量/异步）。
const names = [];
let proto = eda.pcb_Drc;
for (const k of Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_Drc) || {})) names.push(k);
for (const k of Object.getOwnPropertyNames(eda.pcb_Drc || {})) names.push("own:" + k);

function pick(r) {
  let o = r;
  if (typeof r === "string") { try { o = JSON.parse(r); } catch (e) { return { raw: String(r).slice(0, 200) }; } }
  const vs = (o && o.violations) || [];
  const by = {};
  for (const v of vs) {
    const k = (v.ruleName || "?") + "/" + (v.errorType || "") + "/" + (v.obj1Type || "");
    by[k] = (by[k] || 0) + 1;
  }
  return { state: o && o.state, total: o && o.totalCount, n: vs.length, by };
}

const a = pick(await eda.pcb_Drc.checkDetailed());
await new Promise((r) => setTimeout(r, 4000));
const b = pick(await eda.pcb_Drc.checkDetailed());
return { methods: names, first: a, second: b };
