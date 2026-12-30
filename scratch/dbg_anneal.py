import math, random, sys
sys.path.insert(0, ".")
from pcb import geom, place as P

cs = geom.load("runs/pcb_state.json")
nets = geom.nets_of(cs)
box = P.pick_box(cs)
place = P.shelf_pack(cs, box)
rnd = random.Random(7)
cur = dict(place)
cc, _, _ = P.cost(cs, cur, nets, box)
acc = imp = 0
movable = [c for c in cs if c.designator not in ("J1", "BT1")]
T0, T1, iters = 2000.0, 2.0, 5000
for it in range(iters):
    T = T0 * (T1 / T0) ** (it / iters)
    c = rnd.choice(movable)
    x, y, r = cur[c.designator]
    if rnd.random() < 0.35:
        r = (r + 90) % 360
    else:
        step = rnd.choice((P.SNAP, 2 * P.SNAP, 4 * P.SNAP, 8 * P.SNAP, 16 * P.SNAP))
        x += rnd.choice((-1, 0, 1)) * step
        y += rnd.choice((-1, 0, 1)) * step
    cur[c.designator] = (x, y, r)
    nc, _, _ = P.cost(cs, cur, nets, box)
    ok = nc <= cc or rnd.random() < math.exp(-(nc - cc) / max(T, 0.5))
    if ok:
        acc += 1
        if nc < cc:
            imp += 1
        cc = nc
    else:
        cur[c.designator] = (x, y, r)
print("accepted", acc, "improved", imp, "final", cc)
# 单独试一个明显的改进：把 R1 挪到 U4 旁边
