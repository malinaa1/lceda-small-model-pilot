"""PCB 布局 v4：电池座下沉到背面，正面只留元件，板框按"窄板"收紧。

相对 v3 改了什么、为什么
------------------------
1. **BT1（18650 电池座，THT，76×19mm）放到底层**。它是整块板上最大的机械件，
   原来贴在正面底边，白白吃掉正面一半面积，还逼着所有走线绕着它转（上一版那种
   整板大回环就是这么来的）。放背面后：正面 y -110..-806 一条带状区全给元件，
   下面 y -806..-1550 整片空出来当走线区，电池座的 4 个插脚只在 x=215 / x=3085
   两端各留两个窄焊盘，中间通道完全畅通。
2. **板框 3300×2000 → 3300×1550**（83.8×39.4mm）。省下来的正是电池座那块面积：
   正面元件带 + 走线区 = 1550，电池座在背面与正面投影重叠但不占额外板面积。
3. 器件坐标沿用 v3 已验收的相对关系（J1 口朝板外、R1~R5 一排、LED 贴顶边、
   R7/R6/R8 竖放在 LED 正下方、U2 三面绕电容、S1 贴右边）。

坐标一律以"焊盘包围盒中心"为准（用实测尺寸反推 origin），避免"看着在框内、
实际焊盘出框"。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

STATE = ROOT / "runs" / "pcb_state_rot.json"   # 只用来取实测尺寸与 origin 偏移
OUT = ROOT / "runs" / "pcb_place_v4.json"

BOX = [0.0, 0.0, 3450.0, 1350.0]   # x0,y0,x1,y1（原点在板子左上角）   # x0,y0,x1,y1（原点在板子左上角）   # x0,y0,x1,y1（原点在板子左上角，R 的两种语义在此重合）   # x0, y0, x1, y1

# 目标：器件焊盘包围盒中心 (x, y) + 旋转角 [+ 层：1 顶面 / 2 底面]
TARGET = {
    # ① 输入 / 充电（左，Type-C 口朝板外＝朝左）
    "J1": (118, 340, 270),
    "U1": (395, 340, 0),
    "C1": (552, 250, 0),
    "R9": (552, 470, 0),
    # ② 电池座（背面；插脚 x=505/3375、y=400/1160，正好落在正面器件的空隙里）
    "BT1": (1940, 780, 0, 2),
    # ③ 保护 / 监测（R3 翻转 180° 让 TAP 与 R2/R4 同侧）
    "R1": (1420, 260, 0),
    "R2": (1560, 260, 0),
    "R3": (1700, 260, 180),
    "R4": (1840, 320, 0),
    "R5": (1980, 260, 0),
    "U3": (1700, 470, 0),
    "U4": (1990, 490, 0),
    # ④ 稳压（电容三面环绕 U2）
    "U2": (2400, 470, 0),
    "C2": (2245, 470, 0),
    "C4": (2300, 370, 0),
    "C3": (2555, 470, 0),
    # ⑤ 指示（顶边一行，竖放电阻正对 LED 右焊盘下方）
    "D1": (2200, 90, 0),
    "D2": (2500, 90, 0),
    "D3": (2800, 90, 0),
    "R7": (2230, 185, 90),
    "R6": (2530, 185, 90),
    "R8": (2830, 185, 90),
    # ⑥ 开关（右边缘，竖向贴边）
    "S1": (3120, 470, 90),
}

ZONES = {
    "input": [0, -760, 700, -340],
    "battery_back": [150, -1520, 3150, -700],
    "protect": [1350, -820, 2050, -300],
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
            "off": (cx - (c.get("x") or 0), cy - (c.get("y") or 0)),
            "size": (max(xs) - min(xs), max(ys) - min(ys)),
            "rot": c.get("rotation") or 0,
        }

    place = {}
    report = []
    for des, tgt in TARGET.items():
        if des not in info:
            raise SystemExit(f"状态里没有器件 {des}")
        tx, ty, rot = tgt[0], tgt[1], tgt[2]
        layer = tgt[3] if len(tgt) > 3 else 1
        it = info[des]
        ox, oy = it["off"]
        if rot != it["rot"]:
            d = ((rot - it["rot"]) + 360) % 360   # EDA 旋转逆时针为正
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
        if rot != it["rot"] and ((rot - it["rot"]) % 180) == 90:
            w, h = h, w
        row = [round(x, 1), round(y, 1), rot]
        if layer != 1:
            row.append(layer)
        place[des] = row
        report.append((des, w, h, tx, ty, layer))

    x0, y0, x1, y1 = BOX
    errs = []
    boxes = []
    for (des, w, h, cx, cy, layer) in report:
        bx0, bx1 = cx - w / 2, cx + w / 2
        by0, by1 = cy - h / 2, cy + h / 2
        if bx0 < x0 + 10 or bx1 > x1 - 10 or by0 < y0 + 10 or by1 > y1 - 10:
            errs.append(f"{des} 出框或贴边过近：x[{bx0:.0f},{bx1:.0f}] y[{by0:.0f},{by1:.0f}]")
        boxes.append((des, bx0, bx1, by0, by1, layer))
    # 重叠只在同一面才冲突：背面电池座可以压在正面元件投影下面
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if a[5] != b[5]:
                continue
            if a[1] < b[2] and b[1] < a[2] and a[3] < b[4] and b[3] < a[4]:
                errs.append(f"{a[0]} 与 {b[0]} 重叠（同面）")

    used = sum((b[2] - b[1]) * (b[4] - b[3]) for b in boxes if b[5] == 1)
    board = (x1 - x0) * (y1 - y0)

    if errs:
        print("!! 布局自检未通过：")
        for e in errs:
            print("  ", e)
    else:
        print(f"✓ 布局自检通过：{len(place)} 个器件全部在框内、同面无重叠")
    print(f"板框 {x1 - x0:.0f}×{y1 - y0:.0f}mil = {(x1 - x0) * 0.0254:.1f}×{(y1 - y0) * 0.0254:.1f}mm，"
          f"正面元件占板 {used / board * 100:.1f}%")

    OUT.write_text(json.dumps({"box": BOX, "place": place, "zones": ZONES}, ensure_ascii=False), encoding="utf-8")
    print("→", OUT)
    return 0 if not errs else 3


if __name__ == "__main__":
    raise SystemExit(main())
