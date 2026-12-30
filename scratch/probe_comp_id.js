// 探 pcb_PrimitiveComponent 的 id 取法：DRC 的 obj1 = 器件 primitiveId(16) + 焊盘序号。
// 只要拿到器件 primitiveId，就能把 DRC 条目精确对回位号，不再靠坐标猜（坐标实测有偏移）。
const comps = await eda.pcb_PrimitiveComponent.getAll();
const out = [];
for (const c of comps) {
  const rec = { designator: c.getState_Designator() };
  for (const k of Object.getOwnPropertyNames(Object.getPrototypeOf(c) || {})) {
    if (/id|uuid|primitive/i.test(k)) rec[k] = (function () { try { return String(c[k]()); } catch (e) { return "err:" + e.message; } })();
  }
  for (const k of Object.getOwnPropertyNames(c || {})) {
    if (/id|uuid|primitive/i.test(k)) rec["own:" + k] = String(typeof c[k] === "function" ? (function () { try { return c[k](); } catch (e) { return "err"; } })() : c[k]);
  }
  // 焊盘 id 也顺便看一个
  try {
    const pins = await c.getAllPins();
    if (pins && pins.length) {
      const p0 = pins[0];
      rec.pad0 = {};
      for (const k of Object.getOwnPropertyNames(p0 || {})) {
        if (/id|uuid|index/i.test(k)) rec.pad0[k] = String(typeof p0[k] === "function" ? p0[k]() : p0[k]);
      }
      rec.pad0num = p0.getState_PadNumber && p0.getState_PadNumber();
    }
  } catch (e) { rec.padErr = String(e.message); }
  out.push(rec);
}
return out.slice(0, 4);
