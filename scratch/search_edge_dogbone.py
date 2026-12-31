import math
from pathlib import Path
import json

src = Path(r"D:\MOD\LCEDA-PILOT\scratch\plan_dogbone_gnd_fix.py").read_text(encoding="utf-8")
src = src.split("c_c11 = search_dogbone")[0]
# 调整 via 到槽净距为实测合规的 28mil，引线到槽净距 27mil
src = src.replace("if d < 12.0 + CLEAR_SLOT:", "if d < 12.0 + 28.0:")
src = src.replace("if d < tw/2 + CLEAR_SLOT:", "if d < tw/2 + 27.0:")
ns = {}
exec(src, ns)

seg_ok = ns["seg_ok"]
via_pos_ok = ns["via_pos_ok"]

def search_dogbone_from_edge(p, net, tw, ignore_via_id):
    starts = []
    # 生成焊盘内部网格起点（含中心、边缘中点、四角内缩2mil）
    for fx in (-0.45, -0.25, 0.0, 0.25, 0.45):
        for fy in (-0.45, -0.25, 0.0, 0.25, 0.45):
            starts.append((round(p["x"] + fx*p["h"], 2), round(p["y"] + fy*p["w"], 2)))  # rot=-90 时 x向半宽=h/2, y向半高=w/2
    best = []
    for r in range(20, 160, 2):
        for ang in range(0, 360, 2):
            vx = round(p["x"] + r*math.cos(math.radians(ang)), 1)
            vy = round(p["y"] + r*math.sin(math.radians(ang)), 1)
            if not via_pos_ok(vx, vy, net, own_pad=p, ignore_via_id=ignore_via_id):
                continue
            # 找离 vx,vy 最近且能直连的过起点
            starts_sorted = sorted(starts, key=lambda s: math.hypot(s[0]-vx, s[1]-vy))
            for st in starts_sorted[:8]:
                d = math.hypot(st[0]-vx, st[1]-vy)
                if d < 12:  # 短颈太短容易过孔压盘，交给 via_pos_ok 控制
                    continue
                if seg_ok(st[0], st[1], vx, vy, 1, net, tw, ignore_via_id):
                    best.append((d, "direct", [st, (vx, vy)], (vx, vy)))
                    break
            else:
                # 试两段折线（45度）
                st = starts_sorted[0]
                mx, my = vx, st[1]
                if math.hypot(mx-st[0], my-st[1]) > 4 and math.hypot(vx-mx, vy-my) > 4:
                    if seg_ok(st[0], st[1], mx, my, 1, net, tw, ignore_via_id) and seg_ok(mx, my, vx, vy, 1, net, tw, ignore_via_id):
                        best.append((math.hypot(vx-st[0], vy-st[1])*1.05, "L", [st, (mx, my), (vx, vy)], (vx, vy)))
    best.sort(key=lambda t: t[0])
    return best

p_c11 = [p for p in ns["pads"] if p["label"] == "C1_1"][0]
p_j1a = ns["p_j1a"]

bc = search_dogbone_from_edge(p_c11, "GND", 16, "12b71903fae5c743")
bj = search_dogbone_from_edge(p_j1a, "GND", 16, "698bf5ecadc404c1")
print("C1_1 edge-start dogbone:", len(bc), bc[:3])
print("J1_A1B12 edge-start dogbone:", len(bj), bj[:5])

plan = []
if bc:
    b = bc[0]
    # 把 C1_1 引线起点固定为焊盘中心或原起点附近，保证 C1_1 焊盘本身连上
    # 若 st 在 C1_1 焊盘内，EDA 会判定线端点落在焊盘上即导通
    plan.append({"oldViaId": "12b71903fae5c743", "pad": "C1_1", "net": "GND", "path": b[2], "viaXY": b[3]})
if bj:
    b = bj[0]
    plan.append({"oldViaId": "698bf5ecadc404c1", "pad": "J1_A1B12", "net": "GND", "path": b[2], "viaXY": b[3]})

Path(r"D:\MOD\LCEDA-PILOT\runs\dogbone_gnd_fix.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
print("saved plan:", len(plan))
