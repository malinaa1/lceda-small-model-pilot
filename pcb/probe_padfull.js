const pads = await eda.pcb_PrimitivePad.getAll();
const out = { n: pads.length, keys: Object.keys(pads[0]), full: pads[0], shapes: {}, samples: [] };
for (const p of pads) {
  const s = (await p.getState_Pad()) || [];
  const key = s[0] + ":" + s.length;
  out.shapes[key] = (out.shapes[key] || 0) + 1;
  if (out.samples.length < 4) {
    out.samples.push({ pad: s, layer: await p.getState_Layer(), x: await p.getState_X(), y: await p.getState_Y(), net: await p.getState_Net() });
  }
}
return out;
