"""端点吸附：把"离同网焊盘中心只差几 mil"的线段端点精确挪到焊盘中心。

背景（v39 实测）：EDA 有 51 条 `Common / No Connection` 全是指向 Track，
而离线几何裁判认为网络是连通的。差别就在**端点差 0.6~4.4mil 没压到焊盘中心**：
栅格是 5/10mil，焊盘中心几乎不会正好落在格点上，路径末端就带着这点偏移写进板子里。
EDA 的连通性判据按精确几何算，差 4mil 就不认。

做法：只动端点、不动中间点；只在同网焊盘中心 6mil 内才吸附（超过 6mil 说明本来就没接上，
那是布线器的事，不该在这里硬拽）。可重复执行。
"""

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAP = 6.0     # 吸附半径（mil）


def main():
    st = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    src = Path(sys.argv[2])
    dst = Path(sys.argv[3]) if len(sys.argv) > 3 else src
    rt = json.loads(src.read_text(encoding="utf-8"))

    pads_by_net = {}
    for c in st["components"]:
        for p in c.get("pads", []):
            if p.get("net"):
                pads_by_net.setdefault(p["net"], []).append((p["x"], p["y"]))

    moved = 0
    worst = 0.0
    for s in rt["segments"]:
        net = s[0]
        cand = pads_by_net.get(net) or []
        if not cand:
            continue
        for k in (2, 4):   # 起点 (x1,y1) / 终点 (x2,y2)
            px, py = s[k], s[k + 1]
            best = None
            for (qx, qy) in cand:
                d = math.hypot(px - qx, py - qy)
                if best is None or d < best[0]:
                    best = (d, qx, qy)
            if 0.01 < best[0] <= SNAP:
                worst = max(worst, best[0])
                s[k], s[k + 1] = best[1], best[2]
                moved += 1

    rt["snapped"] = {"ends": moved, "maxOffset": round(worst, 2), "radius": SNAP}
    dst.write_text(json.dumps(rt, ensure_ascii=False), encoding="utf-8")
    print(f"端点吸附 {moved} 处，最大偏移 {worst:.2f}mil")


if __name__ == "__main__":
    raise SystemExit(main())
