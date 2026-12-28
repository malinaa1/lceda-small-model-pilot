const a = __CLI__.args || {};
const net = a.net_name;
const x = Number(a.x);
const y = Number(a.y);
const style = String(a.style || "power").toLowerCase();
const rotation = Number(a.rotation || 0);

if (!net || !Number.isFinite(x) || !Number.isFinite(y)) {
  throw new Error("add_power_port 需要 net_name/x/y（原理图坐标单位 10mil）");
}

const identificationMap = {
  power: "Power",
  vcc: "Power",
  gnd: "Ground",
  ground: "Ground",
  agnd: "AnalogGround",
  analogground: "AnalogGround",
  pgnd: "ProtectGround",
  protectground: "ProtectGround",
};
const identification = identificationMap[style];
if (!identification) {
  throw new Error("不支持的电源端口类型：" + style);
}

const flag = await eda.sch_PrimitiveComponent.createNetFlag(identification, net, x, y, rotation, false);
return {
  primitiveId: flag.getState_PrimitiveId(),
  net: flag.getState_Net(),
  x: flag.getState_X(),
  y: flag.getState_Y(),
  rotation: flag.getState_Rotation(),
};
