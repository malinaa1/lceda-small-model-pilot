const o = {};
const poly = eda.pcb_MathPolygon.createPolygon(['R', 1000, 900, 1000, 600, 0, 0]);
o.protoMP = Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_MathPolygon)).join("|");
o.poly = JSON.stringify(poly).slice(0, 400);
o.polyProto = Object.getOwnPropertyNames(Object.getPrototypeOf(poly)).join("|");
for (const k of Object.getOwnPropertyNames(Object.getPrototypeOf(poly))) {
  if (k.indexOf("get") === 0 && o.polyProto) {
    try { o[k] = JSON.stringify(await poly[k]()).slice(0, 300); } catch (e) { o[k] = "ERR"; }
  }
}
const bb = await eda.pcb_MathPolygon.getBoundingBox ? "hasBB" : "noBB";
o.bb = bb;
return JSON.stringify(o).slice(0, 3000);