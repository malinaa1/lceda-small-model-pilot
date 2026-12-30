import sys
sys.path.insert(0, ".")
from pcb import geom, place as P

cs = geom.load("runs/pcb_state.json")
nets = geom.nets_of(cs)
box = P.pick_box(cs)
sp = P.shelf_pack(cs, box)
c0, hp0, v0 = P.cost(cs, sp, nets, box)
print("init cost", c0, "hpwl", hp0, "viol", len(v0))

# 单步：把 C1 挪 500 mil，看代价变不变
sp2 = dict(sp)
x, y, r = sp2["C1"]
sp2["C1"] = (x + 500, y, r)
c1, hp1, v1 = P.cost(cs, sp2, nets, box)
print("C1 +500 -> cost", c1, "hpwl", hp1, "viol", len(v1))

# 再看 hpwl 是否真的随坐标变化
import copy
sp3 = dict(sp)
for k in sp3:
    sp3[k] = (sp3[k][0] + 100, sp3[k][1] + 100, sp3[k][2])
c2, hp2, _ = P.cost(cs, sp3, nets, box)
print("all +100 -> hpwl", hp2)
