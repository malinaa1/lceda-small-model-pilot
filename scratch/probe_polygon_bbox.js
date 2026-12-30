// 直接问几何模块要包围盒，确认 R 的真实语义（是两对角点还是 x,y,w,h）
const mp = eda.pcb_MathPolygon;
const names = ['getBoundingBox', 'getRect', 'getArea', 'getBoundingBoxOfPolygon', 'getPolygonBox',
               'createPolygon', 'getPoints', 'getPolygonPoints', 'getPrimitiveBoundingBox', 'getBox'];
const probe = {};
for (const n of names) probe[n] = typeof mp[n];

const p1 = mp.createPolygon(['R', 0, 0, 3450, 1350, 0, 0]);   // 板框用过的参数
const p2 = mp.createPolygon(['R', 1000, 2000, 1200, 2200, 0, 0]); // 故意非对称，便于分辨

function boxOf(p) {
  for (const n of ['getBoundingBox', 'getRect', 'getBox', 'getPolygonBox']) {
    try { if (typeof p[n] === 'function') return { via: n, v: p[n]() }; } catch (e) { /* next */ }
  }
  return null;
}

const out = { probe, b1: boxOf(p1), b2: boxOf(p2) };
try { out.src1 = p1.getSource(); out.src2 = p2.getSource(); } catch (e) { out.srcErr = String(e).slice(0, 80); }
return out;
