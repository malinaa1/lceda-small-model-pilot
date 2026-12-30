// 量化：有多少焊盘附近根本没有同网络的走线端点（即"布线器以为通了、其实没接上"）
const TOL = 30; // mil
const pads = await eda.pcb_PrimitivePad.getAll();
const lines = await eda.pcb_PrimitiveLine.getAll();

const padRows = [];
for (const p of pads) {
  padRows.push({
    x: p.getState_X(), y: p.getState_Y(),
    net: p.getState_Net ? p.getState_Net() : '',
    layer: p.getState_Layer ? p.getState_Layer() : null,
  });
}

const endpointsByNet = {};
for (const l of lines) {
  const n = l.getState_Net ? l.getState_Net() : '';
  if (!endpointsByNet[n]) endpointsByNet[n] = [];
  endpointsByNet[n].push([l.getState_StartX(), l.getState_StartY()]);
  endpointsByNet[n].push([l.getState_EndX(), l.getState_EndY()]);
}

const lonely = [];
let padsWithNet = 0;
for (const p of padRows) {
  if (!p.net) continue;
  padsWithNet += 1;
  const eps = endpointsByNet[p.net] || [];
  let best = 1e9;
  for (const [x, y] of eps) {
    const d = Math.hypot(x - p.x, y - p.y);
    if (d < best) best = d;
  }
  if (best > TOL) lonely.push({ x: Math.round(p.x), y: Math.round(p.y), net: p.net, layer: p.layer, nearest: Math.round(best) });
}

const lonelyByNet = {};
for (const l of lonely) lonelyByNet[l.net] = (lonelyByNet[l.net] || 0) + 1;

return {
  padTotal: padRows.length,
  padsWithNet,
  lineTotal: lines.length,
  lonelyCount: lonely.length,
  lonelyByNet,
  sample: lonely.slice(0, 18),
};
