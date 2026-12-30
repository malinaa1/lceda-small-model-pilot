"""焊接接头：把"差 1~4mil 没接上"的铜端点对齐到同一坐标，并把末段压到焊盘中心。

实测根因（v37 板）：state 里有 10 对端点相距 0.6~4.4mil 却没重合，另有 135 段带小数坐标；
EDA 的 DRC 把这 51 个"看得见但不接触"的线头判成 No Connection。真实工程师清板会把
这种"接头没焊上"的地方补焊——这里就是同一件事：合并近邻端点、压住焊盘。

冲突检查复用 route.py 的几何判据，绝不为连通牺牲间距。
用法：python pcb\\weld.py <state.json> <route.json> <out.json>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pcb.route as route  # noqa: E402

MERGE = 5.0      # 端点合并半径（mil）
SNAP_PAD = 70.0  # 端点吸到焊盘中心的最大距离（mil）


def main() -> int:
    st = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    rt = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    segs = [list(s) for s in (rt.get("segments") or rt.get("segs") or [])]
    vias = [list(v) for v in rt.get("vias", [])]

    pads = []
    for c in st["components"]:
        for p in c.get("pads", []):
            if p.get("net"):
                pads.append((p["x"], p["y"], p["net"]))

    # 1) 同网同层近邻端点合并
    groups = {}
    for i, s in enumerate(segs):
        for e in (0, 1):
            groups.setdefault((s[0], s[1]), []).append((s[2 + 2 * e], s[3 + 2 * e], i, e))

    merged = 0
    for key, pts in groups.items():
        used = [False] * len(pts)
        for a in range(len(pts)):
            if used[a]:
                continue
            cluster = [pts[a]]
            used[a] = True
            for b in range(a + 1, len(pts)):
                if used[b]:
                    continue
                if math.hypot(pts[a][0] - pts[b][0], pts[a][1] - pts[b][1]) <= MERGE:
                    cluster.append(pts[b])
                    used[b] = True
            if len(cluster) < 2:
                continue
            mx = sum(c[0] for c in cluster) / len(cluster)
            my = sum(c[1] for c in cluster) / len(cluster)
            for (x, y, i, e) in cluster:
                if abs(x - mx) < 1e-9 and abs(y - my) < 1e-9:
                    continue
                segs[i][2 + 2 * e] = round(mx, 1)
                segs[i][3 + 2 * e] = round(my, 1)
                merged += 1

    # 2) 端点吸到焊盘中心（只吸最近的同网焊盘，先查冲突）
    snapped, blocked = 0, 0
    for (px, py, net) in pads:
        best = None
        for i, s in enumerate(segs):
            if s[0] != net:
                continue
            for e in (0, 1):
                d = math.hypot(s[2 + 2 * e] - px, s[3 + 2 * e] - py)
                if best is None or d < best[0]:
                    best = (d, i, e)
        if not best or best[0] == 0:
            continue
        d, i, e = best
        if d > SNAP_PAD:
            continue
        s = segs[i]
        fx, fy = s[2 + 2 * (1 - e)], s[3 + 2 * (1 - e)]
        a = {"x": fx, "y": fy}
        b = {"x": px, "y": py}
        if route._seg_hits_foreign(a, b, pads, net):
            blocked += 1
            continue
        if route._seg_hits_tracks(a, b, segs, net):
            blocked += 1
            continue
        s[2 + 2 * e], s[3 + 2 * e] = px, py
        snapped += 1

    out = {"segments": segs, "vias": vias, "merged": merged, "snapped": snapped, "blocked": blocked}
    Path(sys.argv[3]).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"合并接头端点 {merged} 个 / 压焊盘 {snapped} 处 / 因冲突放弃 {blocked} 处 → {len(segs)} 段 / {len(vias)} 孔")
    print("→", sys.argv[3])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
