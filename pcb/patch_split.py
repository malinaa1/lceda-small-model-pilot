"""定向修补：把离线连通性检查判出的"断网"补上一条铜。

策略（简单但可控）：
1. 读 connect.py 的结论，拿到每个断裂网络的两组焊盘；
2. 在两组之间找**直线可达**的最短配对（与其他网的走线/焊盘保持 MIN_CLEAR）；
3. 输出补线段，交给 apply 写入 EDA，再重新判连通性。

这条修补只做"加法"：不动已有布线，避免把已经通的网改坏。
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CLEAR = 10.0  # mil，与 route.py 的 MIN_CLEAR 同口径


def pt_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def seg_seg(a, b):
    x1, y1, x2, y2 = a
    x3, y3, x4, y4 = b
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    def inter(p1, p2, p3, p4):
        d1, d2 = cross(p3, p4, p1), cross(p3, p4, p2)
        d3, d4 = cross(p1, p2, p3), cross(p1, p2, p4)
        return (d1 * d2 < 0) and (d3 * d4 < 0)
    if inter((x1, y1), (x2, y2), (x3, y3), (x4, y4)):
        return 0.0
    return min(
        pt_seg(x1, y1, x3, y3, x4, y4), pt_seg(x2, y2, x3, y3, x4, y4),
        pt_seg(x3, y3, x1, y1, x2, y2), pt_seg(x4, y4, x1, y1, x2, y2),
    )


def main() -> int:
    st = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    con = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    dst = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "runs" / "pcb_patch_v8.json"

    pads = {}
    allpads = []
    for c in st["components"]:
        for p in c["pads"]:
            key = f"{c['designator']}.{p['num']}"
            rec = {"key": key, "net": p.get("net"), "x": p["x"], "y": p["y"],
                   "half": max(p["w"], p["h"]) / 2.0, "layer": p.get("layer")}
            pads[key] = rec
            allpads.append(rec)

    tracks = st["tracks"]
    vias = st["vias"]

    patches = []
    skipped = []
    for net, groups in con.get("disconnected", {}).items():
        best = None
        for ga in range(len(groups)):
            for gb in range(ga + 1, len(groups)):
                for ka in groups[ga]:
                    for kb in groups[gb]:
                        a, b = pads.get(ka), pads.get(kb)
                        if not a or not b:
                            continue
                        seg = (a["x"], a["y"], b["x"], b["y"])
                        length = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
                        if best and length >= best[0]:
                            continue
                        # 与别的网走线
                        bad = False
                        for t in tracks:
                            if t["net"] == net:
                                continue
                            if seg_seg(seg, (t["x1"], t["y1"], t["x2"], t["y2"])) < CLEAR + t.get("w", 10) / 2:
                                bad = True
                                break
                        if bad:
                            continue
                        # 与别的网焊盘
                        for p in allpads:
                            if p["net"] == net:
                                continue
                            if pt_seg(p["x"], p["y"], *seg) < CLEAR + p["half"] + 5:
                                bad = True
                                break
                        if bad:
                            continue
                        # 与别的网过孔
                        for v in vias:
                            if v["net"] == net:
                                continue
                            if pt_seg(v["x"], v["y"], *seg) < CLEAR + 12:
                                bad = True
                                break
                        if bad:
                            continue
                        best = (length, a, b)
        if best:
            length, a, b = best
            patches.append([net, 1, a["x"], a["y"], b["x"], b["y"], 10])
            print(f"补 {net:8s} {a['key']}→{b['key']} {length:.1f}mil")
        else:
            skipped.append(net)
            print(f"!! {net} 直线不可达，需要 A* 重布")

    dst.write_text(json.dumps({"segments": patches, "vias": [], "skipped": skipped},
                              ensure_ascii=False), encoding="utf-8")
    print(f"→ {dst}  补线 {len(patches)} 条，放弃 {len(skipped)} 个网")
    return 0 if not skipped else 3


if __name__ == "__main__":
    raise SystemExit(main())
