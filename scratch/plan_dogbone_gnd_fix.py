import json
import math
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
data = json.loads((ROOT / "runs" / "canvas_live_now.json").read_text(encoding="utf-8"))
vias, lines, pads = data["vias"], data["lines"], data["pads"]

# 真实槽孔矩形（中心, 半长沿X=hole[2]/2, 半宽沿Y=hole[1]/2，因 rot=-90 将局部长轴转到全局X）
SLOTS = []
for p in pads:
    if p.get("hole") and isinstance(p["hole"], list) and p["hole"][0] == "SLOT" and p["label"].startswith("J1"):
        hx_s, hy_s = p["hole"][2]/2.0, p["hole"][1]/2.0
        SLOTS.append((p["label"], p["x"], p["y"], hx_s, hy_s))
print("REAL SLOTS:", SLOTS)
# 另外之前 CHRG 出口 (2860,310) 撞到的 Slot Region：从 canvas_obs 里查 D3/S1/BT1 附近是否还有非 pad 挖槽；
# DRC 里挖槽 e34e54 距 J1_B1A12(478.6,549) 的违规点 (453,560.89) -> 下方槽 J1_2(456,504.9) 槽顶 y=516.7，J1_B1A12 底 y=537.7？
# 不论细节，下方槽用同样 SLOTS 精确矩形即可。

CLEAR_CU = 24.5
CLEAR_SLOT = 47.0

def pad_half(p):
    a = math.radians(p["rot"] or 0)
    return (abs(p["w"]*math.cos(a)) + abs(p["h"]*math.sin(a)))/2, (abs(p["w"]*math.sin(a)) + abs(p["h"]*math.cos(a)))/2

def seg_dist(x1, y1, x2, y2, px, py):
    dx, dy = x2-x1, y2-y1
    L2 = dx*dx + dy*dy
    t = max(0.0, min(1.0, ((px-x1)*dx + (py-y1)*dy)/L2)) if L2 else 0.0
    return math.hypot(px-(x1+t*dx), py-(y1+t*dy))

def in_rect_oriented(px, py, p):
    hx, hy = pad_half(p)
    return abs(px-p["x"]) <= hx and abs(py-p["y"]) <= hy

def point_seg_ok(px, py, L, net, tw, ignore_via_id=None):
    if px < 228 or px > 3222 or py < 233 or py > 1117:
        return False
    for (sl, sx, sy, shx, shy) in SLOTS:
        # 点到真实槽矩形边缘距离 >= tw/2 + CLEAR_SLOT
        d = math.hypot(max(0.0, abs(px-sx)-shx), max(0.0, abs(py-sy)-shy))
        if d < tw/2 + CLEAR_SLOT:
            return False
    for ln in lines:
        if ln["net"] == net or ln["layer"] != L: continue
        if seg_dist(ln["x1"], ln["y1"], ln["x2"], ln["y2"], px, py) - ln["w"]/2 < tw/2 + CLEAR_CU:
            return False
    for vv in vias:
        if vv["id"] == ignore_via_id: continue
        if math.hypot(vv["x"]-px, vv["y"]-py) - vv["d"]/2 < tw/2 + CLEAR_CU:
            return False
    for p in pads:
        if p["net"] == net: continue
        if p["label"] in [s[0] for s in SLOTS]:
            # 槽孔焊盘铜环外边缘也按槽孔处理，上面 SLOTS 已覆盖（铜环外扩约 5mil，保守点加 8mil 余量在上面 CLEAR_SLOT=47 已含）
            continue
        if not p.get("hole") and p["layer"] not in (L, 12):
            continue
        hx, hy = pad_half(p)
        if math.hypot(max(0, abs(px-p["x"])-hx), max(0, abs(py-p["y"])-hy)) < tw/2 + CLEAR_CU:
            return False
    return True

def seg_ok(x1, y1, x2, y2, L, net, tw, ignore_via_id=None):
    n = max(3, int(math.hypot(x2-x1, y2-y1)/1.5)+1)
    for k in range(n+1):
        t = k/n
        if not point_seg_ok(x1+(x2-x1)*t, y1+(y2-y1)*t, L, net, tw, ignore_via_id):
            return False
    return True

def via_pos_ok(x, y, net, own_pad=None, ignore_via_id=None):
    if x < 228+12 or x > 3222-12 or y < 233+12 or y > 1117-12:
        return False
    for (sl, sx, sy, shx, shy) in SLOTS:
        d = math.hypot(max(0.0, abs(x-sx)-shx), max(0.0, abs(y-sy)-shy))
        if d < 12.0 + CLEAR_SLOT:
            return False
    for ln in lines:
        if ln["net"] == net: continue
        if seg_dist(ln["x1"], ln["y1"], ln["x2"], ln["y2"], x, y) - ln["w"]/2 < 12.0 + CLEAR_CU:
            return False
    for vv in vias:
        if vv["id"] == ignore_via_id: continue
        if math.hypot(vv["x"]-x, vv["y"]-y) - 12.0 < 12.0 + (CLEAR_CU if vv["net"] != net else 18.0):
            return False
    for p in pads:
        if p["label"] in [s[0] for s in SLOTS]:
            continue
        hx, hy = pad_half(p)
        d_edge = math.hypot(max(0, abs(x-p["x"])-hx), max(0, abs(y-p["y"])-hy))
        if p is own_pad:
            if d_edge < 12 + 10:  # 过孔铜盘必须在焊盘外留 >=10mil
                return False
            continue
        # 其它所有焊盘（包括同网络非目标焊盘）也不得压盘/过近
        req = (12.0 + CLEAR_CU) if p["net"] != net else 14.0
        if d_edge < req:
            return False
        if p.get("hole") and math.hypot(x-p["x"], y-p["y"]) < 40:
            return False
    return True

def search_dogbone(p, net, tw, ignore_via_id):
    cands = []
    for r in range(20, 220, 2):
        for ang in range(0, 360, 3):
            x = round(p["x"] + r*math.cos(math.radians(ang)), 1)
            y = round(p["y"] + r*math.sin(math.radians(ang)), 1)
            if not via_pos_ok(x, y, net, own_pad=p, ignore_via_id=ignore_via_id):
                continue
            # 1) 直连斜线（45°或任意小角）
            if seg_ok(p["x"], p["y"], x, y, 1, net, tw, ignore_via_id):
                cands.append((math.hypot(x-p["x"], y-p["y"]), 1.0, [(p["x"], p["y"]), (x, y)], (x, y)))
                continue
            # 2) 45°折线或 L 折线
            dx, dy = x - p["x"], y - p["y"]
            # 折点 M = 先走 45° 或横/纵
            for mid in [(p["x"], y), (x, p["y"]), (p["x"] + (dx-abs(dy)*(1 if dx>=0 else -1)), y), (x, p["y"] + (dy-abs(dx)*(1 if dy>=0 else -1)))]:
                mx, my = round(mid[0], 2), round(mid[1], 2)
                if math.hypot(mx-p["x"], my-p["y"]) < 1 or math.hypot(x-mx, y-my) < 1:
                    continue
                if seg_ok(p["x"], p["y"], mx, my, 1, net, tw, ignore_via_id) and seg_ok(mx, my, x, y, 1, net, tw, ignore_via_id):
                    cands.append((math.hypot(x-p["x"], y-p["y"]), 1.08, [(p["x"], p["y"]), (mx, my), (x, y)], (x, y)))
                    break
    cands.sort(key=lambda t: t[0]*t[1])
    return cands

p_c11 = [p for p in pads if p["label"] == "C1_1"][0]
p_j1a = [p for p in pads if p["label"] == "J1_A1B12"][0]

c_c11 = search_dogbone(p_c11, "GND", 16, "12b71903fae5c743")
print("C1_1 dogbone candidates:", len(c_c11))
for c in c_c11[:5]:
    print("  ", c)

c_j1a = search_dogbone(p_j1a, "GND", 16, "698bf5ecadc404c1")
print("J1_A1B12 dogbone candidates:", len(c_j1a))
for c in c_j1a[:5]:
    print("  ", c)

plan = []
if c_c11:
    best = c_c11[0]
    plan.append({"oldViaId": "12b71903fae5c743", "pad": "C1_1", "net": "GND", "path": best[2], "viaXY": best[3]})
if c_j1a:
    best = c_j1a[0]
    plan.append({"oldViaId": "698bf5ecadc404c1", "pad": "J1_A1B12", "net": "GND", "path": best[2], "viaXY": best[3]})

(ROOT / "runs" / "dogbone_gnd_fix.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
print("PLAN saved:", len(plan), "items")
