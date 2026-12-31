const a = __CLI__.args || {};
const net = a.net_name;
const style = String(a.style || "power").toLowerCase();
const px = Number(a.px);
const py = Number(a.py);
const points = a.points || [];
const tries = Number(a.tries || 4);

const identificationMap = {
  power: "Power", vcc: "Power",
  gnd: "Ground", ground: "Ground",
  agnd: "AnalogGround", analogground: "AnalogGround",
  pgnd: "ProtectGround", protectground: "ProtectGround",
};
const identification = identificationMap[style];
if (!identification || !net || !Number.isFinite(px) || !Number.isFinite(py)) {
  throw new Error("attach_port_draw 参数不完整");
}
if (!Array.isArray(points) || points.length < 2) {
  throw new Error("attach_port_draw points 至少两个点");
}

const segments = [];
for (let i = 0; i < points.length - 1; i++) {
  const p1 = points[i], p2 = points[i + 1];
  segments.push([Number(p1[0]), Number(p1[1]), Number(p2[0]), Number(p2[1])]);
}

const flag = await eda.sch_PrimitiveComponent.createNetFlag(identification, net, px, py, 0, false);
if (!flag) {
  throw new Error("attach_port_draw 电源符号创建失败");
}
const portId = flag.getState_PrimitiveId();

let wire = null;
let lastErr = "";
for (let i = 0; i < tries; i++) {
  try {
    wire = await eda.sch_PrimitiveWire.create(segments, net, null, null, null);
  } catch (e) {
    lastErr = String(e);
    wire = null;
  }
  if (wire) break;
  await new Promise((r) => setTimeout(r, 400 * (i + 1)));
}

if (!wire) {
  // 自清理刚放的端口符号，保证不留悬空电源符号在画布上
  try { await eda.sch_PrimitiveComponent.delete([portId]); } catch (e) {}
  throw new Error("attach_port_draw 导线创建失败（已自清理端口 " + portId + "）：" + lastErr);
}

return {
  port: { primitiveId: portId, net: flag.getState_Net(), x: flag.getState_X(), y: flag.getState_Y() },
  wire: { primitiveId: wire.getState_PrimitiveId(), net: wire.getState_Net() },
};
