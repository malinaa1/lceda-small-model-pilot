// 把 DRC 里 "Common" 类的条目原样打出来（一条一条全字段），不再丢 errorType。
// 之前 run_drc2.js 只留了 rule/t1/t2/x/y，把真正区分"哪种 Common"的字段丢了。
const r = await eda.pcb_Drc.checkDetailed();
let obj = r;
if (typeof r === "string") obj = JSON.parse(r);
const vs = (obj && obj.violations) || [];
const out = [];
for (const v of vs) {
  if (v.ruleName !== "Common") continue;
  out.push({
    keys: Object.keys(v),
    ruleName: v.ruleName,
    errorType: v.errorType,
    explanation: v.explanation,
    obj1: v.obj1, obj1Type: v.obj1Type,
    obj2: v.obj2, obj2Type: v.obj2Type,
    position: v.position,
    minDistance: v.minDistance,
    clearance: v.clearance,
    layerIds: v.layerIds,
  });
  if (out.length >= 4) break;
}
return { state: obj && obj.state, total: obj && obj.totalCount, sample: out };
