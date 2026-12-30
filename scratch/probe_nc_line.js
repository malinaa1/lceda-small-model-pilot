// 把 51 条被判 "No Connection" 的 Track 的原始细节全抓出来：
// 网名、层、两端坐标、宽度，以及"离它最近的本网焊盘"有多远。
// 同时摸一下有没有现成的网络连通性 API 可用。
const nc = ["a93a433038bdf3f7", "7f644641499f5a2e", "dee3e3b5c05d9907", "a1c949fd75f3e350", "aebb04426aeaa3b8",
  "eaa31ff935ba4daf"];
const all = await eda.pcb_PrimitiveLine.getAll();
const byId = new Map();
for (const l of all) byId.set(l.getState_PrimitiveId(), l);

const rows = [];
for (const id of nc) {
  const l = byId.get(id);
  if (!l) { rows.push({ id, missing: true }); continue; }
  rows.push({
    id, net: l.getState_Net(), layer: l.getState_Layer(), w: l.getState_LineWidth(),
    x1: l.getState_StartX(), y1: l.getState_StartY(), x2: l.getState_EndX(), y2: l.getState_EndY(),
  });
}

// 网络相关 API 探测
const keys = Object.keys(eda).filter((k) => /net/i.test(k));

// 焊盘中心列表（含网络），用来量"最近本网焊盘"
const pads = [];
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const pins = (c.getState_Pins && c.getState_Pins()) || [];
  for (const p of pins) pads.push({ net: p.net, x: p.x, y: p.y, layer: p.layer });
}
return { rows, netApis: keys, padCount: pads.length, samplePad: pads[0] };
