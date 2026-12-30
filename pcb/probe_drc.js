// 跑真实 DRC，确认器件是否在板框内
const drc = eda.pcb_Drc;
const out = { methods: Object.getOwnPropertyNames(Object.getPrototypeOf(drc)).filter(n => /check|get|rule|clear|start|result/i.test(n)) };
try {
  const cfg = await drc.getCheckConfig?.();
  out.config = JSON.stringify(cfg).slice(0, 400);
} catch (e) { out.config = "ERR " + String(e).slice(0, 80); }
try {
  const r = await drc.check();
  out.checkRaw = JSON.stringify(r).slice(0, 500);
  const report = await drc.getCheckReport?.();
  out.report = JSON.stringify(report).slice(0, 3000);
  const errs = await drc.getErrorCount?.();
  out.errCount = errs;
} catch (e) { out.checkErr = String(e).slice(0, 300); }
return out;
