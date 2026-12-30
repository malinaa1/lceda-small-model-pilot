const out = {};
async function dump(name, arr, fn) { out[name] = []; for (const o of arr) { try { out[name].push(await fn(o)); } catch (e) { out[name].push("ERR:" + e.message); } } }
const polys = await eda.pcb_PrimitivePolyline.getAll();
await dump("polyline", polys, async o => ({ id: await o.getState_PrimitiveId(), layer: await o.getState_Layer(), poly: await o.getState_Polygon() }));
const regs = await eda.pcb_PrimitiveRegion.getAll();
await dump("region", regs, async o => ({ id: await o.getState_PrimitiveId(), layer: await o.getState_Layer() }));
const fills = await eda.pcb_PrimitiveFill.getAll();
await dump("fill", fills, async o => ({ id: await o.getState_PrimitiveId(), layer: await o.getState_Layer(), net: await o.getState_Net() }));
return JSON.stringify(out).slice(0, 4000);
