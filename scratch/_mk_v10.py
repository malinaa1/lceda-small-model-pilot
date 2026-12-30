"""v10 布局：板框按电池座本体外形（丝印 3059x1583）定，器件按功能区分组。

依据：电池座封装 BAT-TH_BK-18650-PC4 的丝印外框为
(-1523.615,-791.53)~(1535.425,791.53)，即 3059x1583mil；4 个通孔焊盘只在 ±1435/±380。
所以板框 = 本体外形 + 四周 30mil，焊盘落在板内（不在角上），器件全部放进中部走廊，
并且离 4 个通孔焊盘 ≥130mil（通孔不能穿器件/走线）。
"""
import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
st = json.load(open(ROOT / "runs/pcb_state_v95.json", encoding="utf-8"))

# 电池座丝印外框（相对器件原点，mil）
BODY = (-1523.615, -791.53, 1535.425, 791.53)
BT = (1725.0, 675.0)
M = 30.0
box = [BT[0] + BODY[0] - M, BT[1] + BODY[1] - M, BT[0] + BODY[2] + M, BT[1] + BODY[3] + M]
box = [round(v, 1) for v in box]

place = {
    "BT1": [1725, 675, 0, 2],
    # A 电源输入 / 充电
    "J1": [375, 700, 270],
    "C1": [565, 300, 90],
    "U1": [770, 430, 0],
    "R9": [1000, 430, 90],
    "S1": [700, 1230, 0],
    # B 分压梯 + 电量计
    "R1": [1130, 250, 90],
    "R2": [1130, 480, 90],
    "R3": [1130, 710, 90],
    "R4": [1130, 940, 90],
    "R5": [1130, 1170, 90],
    "U2": [1430, 480, 0],
    "C2": [1430, 760, 90],
    "C3": [1600, 1050, 90],
    # C 比较器 / 基准
    "U3": [1950, 480, 0],
    "U4": [2200, 760, 0],
    "C4": [1950, 860, 0],
    # D 指示
    "D1": [2900, 300, 0],
    "R7": [2650, 300, 90],
    "D2": [2900, 700, 0],
    "R6": [2650, 700, 90],
    "D3": [2900, 1100, 0],
    "R8": [2650, 1100, 90],
}

zones = {
    "A_power_in": [250, 150, 1050, 1340],
    "B_gauge": [1080, 150, 1700, 1250],
    "C_sense": [1750, 330, 2350, 1000],
    "D_led": [2550, 200, 3100, 1250],
    "B_batt": box,
}

# ---- 用 v9 实测的“器件原点→焊盘”偏移做旋转映射，校验新坐标 ----
off = {}
for c in st["components"]:
    d = c["designator"]
    off[d] = [(p["x"] - c["x"], p["y"] - c["y"], p["num"], p["w"], p["h"]) for p in c["pads"]]


def rot(dx, dy, r):
    r = int(r) % 360
    if r == 0:
        return dx, dy
    if r == 90:
        return -dy, dx
    if r == 180:
        return -dx, -dy
    return dy, -dx  # 270


def pads_of(des, x, y, r):
    return [(x + rx, y + ry, n, w, h) for (dx, dy, n, w, h) in off[des] for rx, ry in [rot(dx, dy, r)]]


problems = []
X0, Y0, X1, Y1 = box
bt_pads = pads_of("BT1", *place["BT1"][:3])
for des, p in place.items():
    if des == "BT1":
        continue
    x, y, r = p[0], p[1], p[2]
    for px, py, n, w, h in pads_of(des, x, y, r):
        if not (X0 + 20 <= px <= X1 - 20 and Y0 + 20 <= py <= Y1 - 20):
            problems.append(("OUT", des, n, round(px), round(py)))
        for hx, hy, hn, hw, hh in bt_pads:
            if abs(px - hx) < 130 and abs(py - hy) < 130:
                problems.append(("NEAR_HOLE", des, n, round(px), round(py), "hole", hx, hy))

# 同层焊盘 bbox 重叠（含 40mil 间距）
des_list = [d for d in place if d != "BT1"]
for i in range(len(des_list)):
    for j in range(i + 1, len(des_list)):
        a, b = des_list[i], des_list[j]
        pa, pb = pads_of(a, *place[a][:3]), pads_of(b, *place[b][:3])
        ax0 = min(q[0] for q in pa); ax1 = max(q[0] for q in pa)
        ay0 = min(q[1] for q in pa); ay1 = max(q[1] for q in pa)
        bx0 = min(q[0] for q in pb); bx1 = max(q[0] for q in pb)
        by0 = min(q[1] for q in pb); by1 = max(q[1] for q in pb)
        if not (ax1 + 40 < bx0 or bx1 + 40 < ax0 or ay1 + 40 < by0 or by1 + 40 < ay0):
            problems.append(("OVERLAP", a, b))

out = {"box": box, "box_poly": box, "place": place, "zones": zones}
(ROOT / "runs/pcb_place_v10.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

print("board", box, "W", round(box[2] - box[0]), "H", round(box[3] - box[1]))
print("问题数", len(problems))
for r in problems[:25]:
    print(r)
