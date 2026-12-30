const o = {};
for (const args of [[1000, 900], [1000, -146.5]]) {
  const poly = eda.pcb_MathPolygon.createPolygon(['R', args[0], args[1], 1000, 600, 0, 0]);
  const key = "x" + args[0] + "_y" + args[1];
  try { o[key] = JSON.stringify(await poly.discretize()).slice(0, 500); } catch (e) { o[key] = "ERR " + String(e).slice(0, 100); }
}
const bp = eda.pcb_MathPolygon.createPolygon(['R', 171.4, -146.5, 3290.4, 1496.5, 0, 0]);
try { o.boardR = JSON.stringify(await bp.discretize()).slice(0, 500); } catch (e) { o.boardR = "ERR " + String(e).slice(0, 100); }
return JSON.stringify(o).slice(0, 2500);