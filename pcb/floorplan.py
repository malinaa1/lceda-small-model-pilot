"""按工程师思路做布局：先定板框与接口位置，再按功能分区、留通道、对齐。

为什么不用自动布局：shelf_pack 那类"装满箱子"的算法只会把器件压成一排，
既不管信号流向，也不管接口必须放在能插能按的位置 —— 做出来的板子一眼就不像人设计的。

这块板（H09：锂电充电 + 3V3 稳压 + 电压监测）的真实工程分区（v2 紧凑版）：
  ① 输入/充电（左中）：Type-C 贴左边缘能插；TP4056 与其 C1/R9 就近，C1 贴 IC 输入脚
  ② 电池（下）：18650 座横卧底边，占满下部，不挡其它器件，也不压走线区
  ③ 保护/监测（上中）：TL431 + LM393 成组，分压电阻 R1~R5 在其上方一排对齐
  ④ 稳压（右中）：RT9013 + 输入/输出电容，C4 贴输出、C2 贴输入
  ⑤ 指示（右上沿）：三只 LED 贴顶边可见；限流电阻竖放（rot 90）直接串在 LED 下面
  ⑥ 开关（右边缘）：手能按到，与电池正极同侧

v2 相对 v1 的改动：板子从 4200×3000 收到 3300×2400（83.8×61.0mm），
器件从"中间一横带"改成三带分布（上带指示+保护、中带输入/稳压/开关、下带电池），
R6~R8 竖放与 LED 上下对齐，做到"一根直线就能连"。

用法: python pcb\\floorplan.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BOX = (0.0, -2400.0, 3300.0, 0.0)   # x0, y0, x1, y1（mil）；3300×2400 = 83.8×61.0mm
EDGE = 60.0                        # 器件焊盘到板边的最小距离
GAP = 40.0                         # 器件之间的最小间隙（焊盘包络之间）

# 分区布局：designator -> (x, y, rot)
PLACE = {
    # ⑤ 指示（右上沿）：LED 贴顶边，限流电阻竖放正对其右焊盘下方
    "D1":  (2250.0, -150.0, 0),
    "R7":  (2279.5, -292.0, 90),
    "D2":  (2600.0, -150.0, 0),
    "R6":  (2629.5, -292.0, 90),
    "D3":  (2950.0, -150.0, 0),
    "R8":  (2979.5, -292.0, 90),
    # ③ 保护/监测（上中）：两只 IC 成组，分压电阻在上方一排等距对齐
    "U3":  (1450.0, -500.0, 0),
    "U4":  (1780.0, -480.0, 0),
    "R1":  (1200.0, -180.0, 0),
    "R2":  (1420.0, -180.0, 0),
    "R3":  (1640.0, -180.0, 0),
    "R4":  (1860.0, -300.0, 0),
    "R5":  (2080.0, -180.0, 0),
    # ① 输入/充电（左中）：Type-C 贴左边缘
    "J1":  (280.0, -1100.0, 0),
    "U1":  (700.0, -1100.0, 0),
    "C1":  (950.0, -950.0, 0),
    "R9":  (950.0, -1250.0, 0),
    # ④ 稳压（右中）
    "U2":  (2400.0, -1100.0, 0),
    "C2":  (2220.0, -1280.0, 0),
    "C3":  (2560.0, -1250.0, 0),
    "C4":  (2560.0, -930.0, 0),
    # ⑥ 开关（右边缘）
    "S1":  (3100.0, -1100.0, 0),
    # ② 电池（下）
    "BT1": (1650.0, -1900.0, 0),
}

ZONES = {
    "输入/充电": ["J1", "U1", "C1", "R9"],
    "电池": ["BT1"],
    "开关": ["S1"],
    "保护/监测": ["U3", "U4", "R1", "R2", "R3", "R4", "R5"],
    "稳压": ["U2", "C2", "C3", "C4"],
    "指示": ["D1", "D2", "D3", "R6", "R7", "R8"],
}

STATE_FOR_PADS = "runs/pcb_state_floor.json"


def load_local_pads(state_file: str = STATE_FOR_PADS):
    """从当前 dump 反推每个器件的"封装本地焊盘坐标"（已去旋转）。"""
    st = json.loads((ROOT / state_file).read_text(encoding="utf-8"))
    out = {}
    for c in st["components"]:
        deg = c.get("rotation", 0)
        rel = []
        for p in c["pads"]:
            dx, dy = p["x"] - c["x"], p["y"] - c["y"]
            a = math.radians(-deg)
            lx = dx * math.cos(a) - dy * math.sin(a)
            ly = dx * math.sin(a) + dy * math.cos(a)
            rel.append((lx, ly, p))
        out[c["designator"]] = rel
    return out


def bbox_at(rel, x, y, deg, margin=GAP / 2):
    a = math.radians(deg)
    pts = []
    for lx, ly, p in rel:
        rx = lx * math.cos(a) - ly * math.sin(a)
        ry = lx * math.sin(a) + ly * math.cos(a)
        hw = max(p["w"], p["h"]) / 2
        pts.append((x + rx - hw - margin, y + ry - hw - margin,
                    x + rx + hw + margin, y + ry + hw + margin))
    return (min(p[0] for p in pts), min(p[1] for p in pts),
            max(p[2] for p in pts), max(p[3] for p in pts))


def main() -> int:
    rel = load_local_pads()
    x0, y0, x1, y1 = BOX
    miss = [d for d in PLACE if d not in rel]
    if miss:
        print("!! 缺器件几何：", miss)
        return 2

    boxes = {d: bbox_at(rel[d], *PLACE[d]) for d in PLACE}

    print(f"板框 {x1 - x0:.0f}×{y1 - y0:.0f}mil = {(x1 - x0) * 0.0254:.1f}×{(y1 - y0) * 0.0254:.1f}mm")
    bad = []
    for d, b in sorted(boxes.items()):
        if b[0] < x0 + EDGE * 0.5 or b[1] < y0 + EDGE * 0.5 or b[2] > x1 - EDGE * 0.5 or b[3] > y1 - EDGE * 0.5:
            bad.append((d, "出框/贴边", [round(v) for v in b]))
    keys = sorted(boxes)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            ra, rb = boxes[a], boxes[b]
            ox = min(ra[2], rb[2]) - max(ra[0], rb[0])
            oy = min(ra[3], rb[3]) - max(ra[1], rb[1])
            if ox > 0 and oy > 0:
                bad.append((f"{a}/{b}", "重叠", [round(ox), round(oy)]))

    # 利用率：器件包络并集面积 / 板面积（工程上 45%~75% 才算排得紧凑但不拥挤）
    cell = 10.0
    nx = int((x1 - x0) / cell)
    ny = int((y1 - y0) / cell)
    grid = [[0] * ny for _ in range(nx)]
    for d, (ax0, ay0, ax1_, ay1_) in boxes.items():
        i0 = max(0, int((ax0 - x0) / cell))
        i1 = min(nx - 1, int((ax1_ - x0) / cell))
        j0 = max(0, int((ay0 - y0) / cell))
        j1 = min(ny - 1, int((ay1_ - y0) / cell))
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                grid[i][j] = 1
    used = sum(sum(r) for r in grid) * cell * cell
    board = (x1 - x0) * (y1 - y0)
    print(f"器件包络占板面积 {used / board * 100:.1f}%（{used / 1e6:.2f} 平方英寸 / 板 {board / 1e6:.2f} 平方英寸）")

    if bad:
        print("!! 布局自检未过：")
        for b in bad:
            print("   ", b)
    else:
        print("✓ 布局自检通过：全部在板框内、无重叠")

    out = {
        "box": list(BOX),
        "place": {d: [PLACE[d][0], PLACE[d][1], PLACE[d][2]] for d in PLACE},
        "zones": ZONES,
    }
    dst = ROOT / "runs" / "pcb_place_floor.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("→", dst)
    return 0 if not bad else 3


if __name__ == "__main__":
    raise SystemExit(main())



