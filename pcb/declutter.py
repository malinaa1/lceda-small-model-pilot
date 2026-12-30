"""布局解压：把互相贴太紧的器件按最小分离矢量推开，给布线留出通道。

为什么需要：shelf_pack 的代价函数只算 HPWL 和电容贴身，不管"两个器件的封装间隙有多小"，
于是 TL431/LM393 和它周围那圈电阻电容挤成一团，布线器在那块区域怎么都布不进去
（实测：VREF/TAP/LBO 三条网反复重布都失败，坐标全落在 (2385..2900, -1500..-1290)）。

做法：矩形分离最小平移向量（MST 的思路），只推"可动"的小件，J1/BT1/S1/D1-D3 这些
贴边定位的器件钉死不动。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PINNED = {"J1", "BT1", "S1", "D1", "D2", "D3"}
MARGIN = 22.0   # 封装间距（mil）：0603 之间留 0.55mm，比手贴板还宽松一点


def bbox_of(st):
    out = {}
    for c in st["components"]:
        xs = [p["x"] for p in c["pads"]]
        ys = [p["y"] for p in c["pads"]]
        if not xs:
            continue
        out[c["designator"]] = [
            min(xs) - MARGIN, min(ys) - MARGIN, max(xs) + MARGIN, max(ys) + MARGIN,
        ]
    return out


def main() -> int:
    state_p = Path(sys.argv[1])
    place_p = Path(sys.argv[2])
    out_p = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "runs" / "pcb_place_v8.json"

    st = json.loads(state_p.read_text(encoding="utf-8"))
    pl = json.loads(place_p.read_text(encoding="utf-8"))
    box = pl["box"]
    x0, y0, x1, y1 = box

    boxes = bbox_of(st)
    pos = {}
    for c in st["components"]:
        d = c["designator"]
        pos[d] = [c["x"], c["y"], c.get("rotation", 0)]
    # 用 place 文件里的位姿（更权威，可能就是刚应用的那份）
    for d, v in (pl.get("placement") or {}).items():
        if d in pos:
            pos[d] = [v[0], v[1], v[2]]

    # 重算 bbox 中心偏移：把 bbox 平移到器件原点
    shift = {}
    for c in st["components"]:
        d = c["designator"]
        xs = [p["x"] for p in c["pads"]]
        ys = [p["y"] for p in c["pads"]]
        if not xs:
            continue
        shift[d] = ((min(xs) + max(xs)) / 2 - c["x"], (min(ys) + max(ys)) / 2 - c["y"])

    def rect(d):
        bx = boxes[d]
        ox, oy = shift[d]
        px, py = pos[d][0], pos[d][1]
        return [bx[0] - ox + px, bx[1] - oy + py, bx[2] - ox + px, bx[3] - oy + py]

    moved_total = 0
    for it in range(400):
        moved = 0
        ds = sorted(boxes)
        for i in range(len(ds)):
            for j in range(i + 1, len(ds)):
                a, b = ds[i], ds[j]
                ra, rb = rect(a), rect(b)
                ox = min(ra[2], rb[2]) - max(ra[0], rb[0])
                oy = min(ra[3], rb[3]) - max(ra[1], rb[1])
                if ox <= 0 or oy <= 0:
                    continue
                # 谁可动：钉死的优先推另一个
                if a in PINNED and b in PINNED:
                    continue
                if a in PINNED:
                    mv, dx, dy = b, 0.0, 0.0
                elif b in PINNED:
                    mv, dx, dy = a, 0.0, 0.0
                else:
                    area_a = (ra[2] - ra[0]) * (ra[3] - ra[1])
                    area_b = (rb[2] - rb[0]) * (rb[3] - rb[1])
                    mv = a if area_a <= area_b else b
                    dx = dy = 0.0
                # 沿重叠较小的轴分离（走最短的路）
                if ox < oy:
                    s = ox + 1.0
                    sign = 1 if rect(mv)[0] >= rect(a if mv is b else b)[0] else -1
                    pos[mv][0] += sign * s
                else:
                    s = oy + 1.0
                    sign = 1 if rect(mv)[1] >= rect(a if mv is b else b)[1] else -1
                    pos[mv][1] += sign * s
                # 夹在板内
                px, py = pos[mv][0], pos[mv][1]
                r = rect(mv)
                if r[0] < x0 + 25:
                    pos[mv][0] += x0 + 25 - r[0]
                if r[2] > x1 - 25:
                    pos[mv][0] -= r[2] - (x1 - 25)
                if r[1] < y0 + 25:
                    pos[mv][1] += y0 + 25 - r[1]
                if r[3] > y1 - 25:
                    pos[mv][1] -= r[3] - (y1 - 25)
                moved += 1
        moved_total += moved
        if moved == 0:
            break

    placement = {d: [round(v[0], 2), round(v[1], 2), v[2]] for d, v in pos.items()}
    out = dict(pl)
    out["placement"] = placement
    out["declutter_iterations"] = it + 1
    out["declutter_moves"] = moved_total
    out_p.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"解压 {it + 1} 轮 / 共推动 {moved_total} 次 → {out_p}")
    for d in sorted(placement):
        print(f"   {d:4s} {placement[d][0]:8.1f} {placement[d][1]:9.1f} rot{placement[d][2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
