const classes = ["Arc","Line","Region","Fill","String","Polyline","Image","Dimension","Pour","Poured","Pad","Via","Object"];
const out = {};
for (const c of classes) {
  const cls = eda["pcb_Primitive" + c];
  if (!cls || !cls.getAll) { out[c] = "n/a"; continue; }
  let arr;
  try { arr = await cls.getAll(); } catch (e) { out[c] = "ERR " + String(e).slice(0, 60); continue; }
  const byLayer = {};
  let sampleKeys = "";
  for (const o of arr) {
    let L = "?";
    try { L = String(await o.getState_Layer()); } catch (e) {}
    byLayer[L] = (byLayer[L] || 0) + 1;
    if (!sampleKeys) sampleKeys = Object.getOwnPropertyNames(Object.getPrototypeOf(o)).filter(k => k.indexOf("getState") === 0).join(",");
  }
  out[c] = { n: arr.length, byLayer: byLayer, keys: sampleKeys.slice(0, 260) };
}
return JSON.stringify(out).slice(0, 5000);