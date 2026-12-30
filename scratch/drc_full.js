// 完整版 DRC dump：保留 ruleName / errorType / obj1 / obj1Type / position 全部字段。
// run_drc2.js 把 errorType 丢了，导致 "Common/No Connection" 看不出是焊盘还是导线被判未连接。
const r = await eda.pcb_Drc.checkDetailed();
let obj = r;
if (typeof r === "string") obj = JSON.parse(r);
const vs = (obj && obj.violations) || [];
const items = vs.map((v) => ({
  rule: v.ruleName, et: v.errorType, t1: v.obj1Type, o1: v.obj1,
  t2: v.obj2Type, o2: v.obj2,
  x: Math.round(((v.position && v.position.x) || 0) * 10) / 10,
  y: Math.round(((v.position && v.position.y) || 0) * 10) / 10,
  min: v.minDistance, need: v.clearance, layers: v.layerIds,
}));
const by = {};
for (const v of items) {
  const k = v.rule + "/" + v.et + "/" + v.t1;
  by[k] = (by[k] || 0) + 1;
}
return { state: obj && obj.state, total: obj && obj.totalCount, n: items.length, by, items };
