const r = await eda.pcb_Drc.checkDetailed();
let obj = r;
if (typeof r === "string") obj = JSON.parse(r);
const vs = (obj && obj.violations) || [];
const slim = vs.map((v) => ({
  rule: v.ruleName, t1: v.obj1Type, t2: v.obj2Type, o1: v.obj1, o2: v.obj2,
  x: Math.round((v.position && v.position.x) || 0), y: Math.round((v.position && v.position.y) || 0),
  min: v.minDistance, need: v.clearance, why: v.explanation,
}));
return { state: obj && obj.state, total: obj && obj.totalCount, count: vs.length, items: slim };
