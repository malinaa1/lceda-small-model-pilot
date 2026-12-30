"""PCB 布局 v3：紧凑四带（输入→电池→稳压→监测/指示），Type-C 口朝板框外侧。

设计要点（按工程师习惯，不是把器件"摆开"）：
1. **接口朝外**：Type-C 竖向 90° 放在左边框，插口朝板外，整机壳开孔在侧面，线从板外插进来。
   上一版把口朝板内（朝下），是功能性错误——插不进去。
2. **按信号流排**：J1(输入) → U1(充电) → BT1(电池) → U2(稳压) → U3/U4(保护监测) → LED(指示)。
   电源路径是一条从左到右的直线，不走回头路。
3. **紧凑**：板 3300×1800mil（83.8×45.7mm），同一功能簇内间距 60~120mil，
   0603 统一横向 0°（限流电阻跟 LED 对齐时才竖放），IC 同向。
4. **贴边**：J1 贴左边、S1 贴右边、D1~D3 贴顶边、BT1 贴底边。

坐标一律以"焊盘包围盒中心"为准（用实测尺寸反推 origin），这样不会出现"看着在框内、
实际焊盘出框"的偏差。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

STATE = ROOT / "runs" / "pcb_state_rot.json"   # 只用来取实测尺寸与 origin 偏移
OUT = ROOT / "runs" / "pcb_place_v3.json"

BOX = [0.0, -2000.0, 3300.0, 0.0]   # x0, y0, x1, y1

# 目标：器件焊盘包围盒中心 (x, y) + 旋转角
TARGET = {
    # ① 输入 / 充电（左，Type-C 口朝板外）
    "J1": (118, -520, 270),
    "U1": (395, -520, 0),
    "C1": (552, -400, 0),
    "R9": (552, -640, 0),
    # ② 电池（底部，贴底边）
    "BT1": (1650, -1340, 0),
    # ③ 保护 / 监测（中上；R3 翻转 180° 让 TAP 与 R2/R4 同侧）
    "R1": (1420, -360, 0),
    "R2": (1560, -360, 0),
    "R3": (1700, -360, 180),
    "R4": (1840, -470, 0),
    "R5": (1980, -360, 0),
    "U3": (1700, -700, 0),
    "U4": (1990, -740, 0),
    # ④ 稳压（右中，电容三面环绕 U2）
    "U2": (2400, -700, 0),
    "C2": (2245, -700, 0),
    "C4": (2300, -400, 0),
    "C3": (2555, -700, 0),
    # ⑤ 指示（顶边一行，竖放电阻正对 LED 右焊盘下方）
    "D1": (2200, -110, 0),
    "D2": (2500, -110, 0),
    "D3": (2800, -110, 0),
    "R7": (2230, -240, 90),
    "R6": (2530, -240, 90),
    "R8": (2830, -240, 90),
    # ⑥ 开关（右边缘，竖向贴边）
    "S1": (3120, -700, 90),
}

ZONES = {
    "input": [0, -760, 700, -340],
    "battery": [150, -2000, 3150, -960],
    "protect": [1350, -800, 2050, -300],
    "reg": [2200, -800, 2600, -520],
    "led": [2100, -320, 2900, -60],
    "sw": [3000, -820, 3300, -580],
}

def main() -> int:
    st = json.loads(STATE.read_text(encoding="utf-8"))
    info = {}
    for c in st["components"]:
        ps = c.get("pads") or []
        if not ps:
            continue
        xs = [p["x"] for p in ps]
        ys = [p["y"] for p in ps]
        cx = (min(xs) + max(xs)) / 2
        cy = (min(ys) + max(ys)) / 2
        info[c["designator"]] = {
            "origin": (c.get("x"), c.get("y")),
            "off": (cx - (c.get("x") or 0), cy - (c.get("y") or 0)),
            "size": (max(xs) - min(xs), max(ys) - min(ys)),
            "rot": c.get("rotation") or 0,
        }

    place = {}
    report = []
    for des, (tx, ty, rot) in TARGET.items():
        if des not in info:
            raise SystemExit(f"状态里没有器件 {des}")
        it = info[des]
        ox, oy = it["off"]
        if rot != it["rot"]:
            # 旋转 90° 时偏移矢量跟着转（EDA 逆时针为正）
            d = ((rot - it["rot"]) + 360) % 360
            if d == 90:
                ox, oy = -oy, ox
            elif d == 180:
                ox, oy = -ox, -oy
            elif d == 270:
                ox, oy = oy, -ox
            else:
                raise SystemExit(f"{des} 只支持 90 的整数倍旋转，收到 {rot}")
        x = tx - ox
        y = ty - oy
        w, h = it["size"]
        # size 是"当前旋转角下"实测的，只有真的转了 90° 才交换宽高
        if rot != it["rot"] and ((rot - it["rot"]) % 180) == 90:
            w, h = h, w
        place[des] = [round(x, 1), round(y, 1), rot]
        report.append((des, w, h, tx, ty))

    # 板框与器件自检：焊盘包围盒必须在框内、两两不重叠
    x0, y0, x1, y1 = BOX
    errs = []
    boxes = []
    for (des, w, h, cx, cy) in report:
        bx0, bx1 = cx - w / 2, cx + w / 2
        by0, by1 = cy - h / 2, cy + h / 2
        if bx0 < x0 + 10 or bx1 > x1 - 10 or by0 < y0 + 10 or by1 > y1 - 10:
            errs.append(f"{des} 出框或贴边过近：x[{bx0:.0f},{bx1:.0f}] y[{by0:.0f},{by1:.0f}]")
        boxes.append((des, bx0, bx1, by0, by1))
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if a[1] < b[2] and b[1] < a[2] and a[3] < b[4] and b[3] < a[4]:
                errs.append(f"{a[0]} 与 {b[0]} 重叠")

    used = sum((b[2] - b[1]) * (b[4] - b[3]) for b in boxes)
    board = (x1 - x0) * (y1 - y0)

    if errs:
        print("!! 布局自检未通过：")
        for e in errs:
            print("  ", e)
    else:
        print(f"✓ 布局自检通过：{len(place)} 个器件全部在框内、无重叠")
    print(f"板框 {x1 - x0:.0f}×{y1 - y0:.0f}mil = {(x1 - x0) * 0.0254:.1f}×{(y1 - y0) * 0.0254:.1f}mm，"
          f"器件包络占板 {used / board * 100:.1f}%")

    OUT.write_text(json.dumps({"box": BOX, "place": place, "zones": ZONES}, ensure_ascii=False), encoding="utf-8")
    print("→", OUT)
    return 0 if not errs else 3


if __name__ == "__main__":
    raise SystemExit(main())






