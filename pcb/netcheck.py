"""网络连通性裁判：把一版布线按"电气上真的连通了吗"拆成连通块。

为什么需要它：EDA 的 No Connection 是按对象逐条报的（v39 那 51 条全是 Track），
看不出"哪几段自成一座孤岛"。本脚本用并查集把**段-段（含 T 型交接）-过孔-焊盘**连起来，
然后逐网络报告连通块数量、每块有几个焊盘、以及哪些焊盘落在孤岛上。

判据（全部几何，mil）：
  两条段相连 = 端点重合，或某段端点到另一段线段的距离 <= (w1+w2)/2
  过孔连通两层 = 该点与两侧段端点距离 <= 过孔半径
  焊盘连通     = 段端点/线段到焊盘中心的距离落在焊盘外接矩形内（ELLIPSE 用椭圆判据）
"""

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pt_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def in_pad(px, py, p, tol=2.0):
    w, h = (p.get("w") or 30.0), (p.get("h") or 30.0)
    if (p.get("shape") or "RECT") == "ELLIPSE":
        return math.hypot((px - p["x"]) / (w / 2 + tol), (py - p["y"]) / (h / 2 + tol)) <= 1.0
    return abs(px - p["x"]) <= w / 2 + tol and abs(py - p["y"]) <= h / 2 + tol


class UF:
    def __init__(self):
        self.p = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def main():
    st = json.load(open(sys.argv[1], encoding="utf-8"))
    rt = json.load(open(sys.argv[2], encoding="utf-8"))
    segs = [list(s) + ([10.0] if len(s) == 6 else []) for s in rt["segments"]]
    vias = rt.get("vias") or []
    pads = [(p, c.get("designator")) for c in st["components"] for p in c.get("pads", []) if p.get("net")]

    bynet = defaultdict(list)
    for s in segs:
        bynet[s[0]].append(s)

    total_islands = 0
    for net in sorted(bynet):
        lst = bynet[net]
        uf = UF()
        for i, s in enumerate(lst):
            uf.find(("s", i))
        # 段-段
        for i, a in enumerate(lst):
            for j in range(i + 1, len(lst)):
                b = lst[j]
                if a[1] != b[1]:      # 不同层必须靠过孔，不能直接连
                    continue
                lim = (a[6] + b[6]) / 2
                if (math.hypot(a[2] - b[2], a[3] - b[3]) <= lim
                        or math.hypot(a[2] - b[4], a[3] - b[5]) <= lim
                        or math.hypot(a[4] - b[2], a[5] - b[3]) <= lim
                        or math.hypot(a[4] - b[4], a[5] - b[5]) <= lim
                        or pt_seg(a[2], a[3], b[2], b[3], b[4], b[5]) <= lim
                        or pt_seg(a[4], a[5], b[2], b[3], b[4], b[5]) <= lim):
                    uf.union(("s", i), ("s", j))
        # 过孔
        for k, v in enumerate(vias):
            vnet, _layer, vx, vy = v[0], v[1], v[2], v[3]
            if vnet != net:
                continue
            for i, s in enumerate(lst):
                if pt_seg(vx, vy, s[2], s[3], s[4], s[5]) <= 12 + s[6] / 2:
                    uf.union(("v", k), ("s", i))
        # 焊盘
        npads = 0
        for pi, (p, ref) in enumerate(pads):
            if p["net"] != net:
                continue
            npads += 1
            for i, s in enumerate(lst):
                if (in_pad(s[2], s[3], p) or in_pad(s[4], s[5], p)
                        or pt_seg(p["x"], p["y"], s[2], s[3], s[4], s[5]) <= 1.0):
                    uf.union(("p", pi), ("s", i))
            for k, v in enumerate(vias):
                if v[0] == net and math.hypot(v[2] - p["x"], v[3] - p["y"]) <= 1 + (p.get("w") or 0) / 2:
                    uf.union(("p", pi), ("v", k))
        groups = defaultdict(list)
        for node in list(uf.p):
            groups[uf.find(node)].append(node)
        gpads = [sum(1 for n in g if n[0] == "p") for g in groups.values()]
        if len(groups) > 1:
            total_islands += 1
            bad = [i for i, n in enumerate(gpads) if n == 0]
            print(f"{net:<8} 段 {len(lst):>4} 焊盘 {npads:>3} 连通块 {len(groups):>2} "
                  f"块内焊盘 {sorted(gpads, reverse=True)[:8]}  无焊盘块 {len(bad)}")
            for gi in bad[:3]:
                nodes = groups[list(groups)[gi]]
                ss = [lst[n[1]] for n in nodes if n[0] == "s"]
                if ss:
                    xs = [s[2] for s in ss] + [s[4] for s in ss]
                    ys = [s[3] for s in ss] + [s[5] for s in ss]
                    print(f"    孤岛 {len(ss)} 段 @ x[{min(xs):.0f},{max(xs):.0f}] y[{min(ys):.0f},{max(ys):.0f}]")
    print(f"有孤岛的网络 {total_islands} 个" if total_islands else "所有网络单连通（无孤岛）")
    return 0 if total_islands == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
