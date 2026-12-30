"""清理悬空铜：把每条网络的走线按几何连通性分组成簇，丢掉"没有接任何焊盘/过孔"的簇。

EDA 的 DRC 会把"线头没接任何东西"报成 No Connection（实测 84 → 铺铜后 51 条全是
line-none，即悬空线头）。真实工程师清板时也是先删悬空短线，再复核连通性。

用法：python pcb\\tidy.py <state.json> <route.json> <out.json>
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TOL = 4.0        # 端点视为相接的容差（mil）
ANCHOR_R = 45.0  # 端点落在焊盘中心这个半径内即认为接上焊盘


def _seg_pt(x1, y1, x2, y2, px, py):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _parent(uf, a):
    while uf[a] != a:
        uf[a] = uf[uf[a]]
        a = uf[a]
    return a


def _union(uf, a, b):
    ra, rb = _parent(uf, a), _parent(uf, b)
    if ra != rb:
        uf[rb] = ra


def tidy(state, route):
    pads_by_net = {}
    for c in state["components"]:
        for p in c.get("pads", []):
            n = p.get("net")
            if n:
                pads_by_net.setdefault(n, []).append((p["x"], p["y"]))
    vias_by_net = {}
    for v in route.get("vias", []):
        vias_by_net.setdefault(v[0], []).append((v[1], v[2]))

    segs_by_net = {}
    for s in route.get("segments", route.get("segs", [])):
        segs_by_net.setdefault(s[0], []).append(s)

    keep = []
    dropped = 0
    for net, segs in segs_by_net.items():
        n = len(segs)
        uf = list(range(n))
        for i in range(n):
            for j in range(i + 1, n):
                if uf[i] == uf[j]:
                    continue
                a, b = segs[i], segs[j]
                # 两条线端点到对方线段距离足够近即视为同簇
                d = min(
                    _seg_pt(a[2], a[3], a[4], a[5], b[2], b[3]),
                    _seg_pt(a[2], a[3], a[4], a[5], b[4], b[5]),
                    _seg_pt(b[2], b[3], b[4], b[5], a[2], a[3]),
                    _seg_pt(b[2], b[3], b[4], b[5], a[4], a[5]),
                )
                if d <= TOL:
                    _union(uf, i, j)

        anchors = list(pads_by_net.get(net, [])) + list(vias_by_net.get(net, []))
        rooted = set()
        for i, s in enumerate(segs):
            for (ax, ay) in anchors:
                if min(math.hypot(ax - s[2], ay - s[3]), math.hypot(ax - s[4], ay - s[5])) <= ANCHOR_R:
                    rooted.add(_parent(uf, i))
                    break
        # 过孔本身也要算根：过孔落在某条线的端点上
        for i, s in enumerate(segs):
            for vv in route.get("vias", []):
                if vv[0] != net:
                    continue
                if min(math.hypot(vv[1] - s[2], vv[2] - s[3]), math.hypot(vv[1] - s[4], vv[2] - s[5])) <= TOL:
                    rooted.add(_parent(uf, i))

        for i, s in enumerate(segs):
            if _parent(uf, i) in rooted:
                keep.append(s)
            else:
                dropped += 1

    keep.sort(key=lambda s: (s[0], s[2], s[3]))
    out = {"segments": keep, "segs": keep, "vias": route.get("vias", [])}
    return out, dropped


def main():
    state = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    route = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    out, dropped = tidy(state, route)
    Path(sys.argv[3]).write_text(json.dumps(out), encoding="utf-8")
    print(f"悬空段删除 {dropped} → 保留 {len(out['segments'])} 段 / {len(out['vias'])} 孔")


if __name__ == "__main__":
    main()

