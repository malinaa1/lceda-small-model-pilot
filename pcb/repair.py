"""DRC 驱动的拆线重布（rip-up & reroute）。

为什么要有这一层：布线器再怎么改，总会漏掉少数几何冲突——铜桥绕过 A*、45° 倒角在
拐角处切近邻线、焊盘逃逸在密脚连接器里挤到 10mil。靠人手逐条调是没尽头的，正确做法是
把"离线几何检查"当成裁判，裁判判谁违规就拆谁、把违规点封成墙再重布，直到裁判不再判。

每一轮都只接受"违例数下降"的方案，最差也保留历史上的最好一版，所以这个循环不会把板子越改越糟。
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pcb import analyze as A  # noqa: E402
from pcb import geom  # noqa: E402
from pcb import route as R  # noqa: E402


def violations(segs: list[tuple], lim: float = None) -> list[tuple]:
    lim = lim if lim is not None else (geom.TRACK_W + geom.MIN_CLEAR - 0.5)
    out = []
    for i in range(len(segs)):
        n1, l1, x1, y1, x2, y2 = segs[i]
        for j in range(i + 1, len(segs)):
            n2, l2, a, b, c, d = segs[j]
            if n1 == n2 or l1 != l2:
                continue
            dd = A.seg_seg_dist((x1, y1, x2, y2), (a, b, c, d))
            if dd < lim:
                out.append((dd, i, j))
    out.sort()
    return out


def route_subset(state: dict, box, only: set[str], fixed: list[tuple], extra_walls: list[tuple],
                 order_override: dict | None = None) -> dict:
    """只布 only 里的网络，fixed 里的段先占格，extra_walls 是要封死的格点。"""
    comps = state["components"]
    net_names = sorted({p["net"] for c in comps for p in R.pads_of(c) if p["net"]})
    nets_map = {n: k + 1 for k, n in enumerate(net_names)}
    grid = R.Grid(box)
    R.build_obstacles(grid, comps, nets_map)

    for s in fixed:
        R.mark_seg(grid, nets_map.get(s[0], 0), s[2], s[3], s[4], s[5])
    for x, y in extra_walls:
        i, j = grid.cell(x, y)
        for di in (-2, -1, 0, 1, 2):
            for dj in (-2, -1, 0, 1, 2):
                grid.blocked[0][max(0, min(grid.nx - 1, i + di))][max(0, min(grid.ny - 1, j + dj))] = True

    pads_by_net: dict[str, list[dict]] = {}
    for c in comps:
        for p in R.pads_of(c):
            if p["net"]:
                pads_by_net.setdefault(p["net"], []).append(p)

    all_pads = [(p["x"], p["y"], p["net"]) for c in comps for p in R.pads_of(c)]
    segs_all: list[tuple] = list(fixed)
    vias_all, failed, bridged = [], [], []
    for net in sorted((n for n in pads_by_net if n in only),
                      key=lambda n: (order_override.get(n, 999) if order_override else 0,
                                     -len(pads_by_net[n]), n)):
        pads = pads_by_net[net]
        net_id = nets_map[net]
        if len(pads) < 2:
            continue
        pts = [(p["x"], p["y"]) for p in pads]
        terminals = [R.terminal_cells(grid, p, nets_map) for p in pads]
        edges = R.mst_edges(pts)
        edges.sort(key=lambda e: (pts[e[0]][0] - pts[e[1]][0]) ** 2 + (pts[e[0]][1] - pts[e[1]][1]) ** 2)
        for a, b in edges:
            path, _ = R.astar(grid, net_id, terminals[a], terminals[b])
            if path is None:
                if (not R._seg_hits_foreign(pads[a], pads[b], all_pads, net)
                        and not R._seg_hits_tracks(pads[a], pads[b], segs_all, net)):
                    segs_all.append((net, 1, pads[a]["x"], pads[a]["y"], pads[b]["x"], pads[b]["y"]))
                    bridged.append({"net": net, "a": [pads[a]["x"], pads[a]["y"]], "b": [pads[b]["x"], pads[b]["y"]]})
                    R.mark_seg(grid, net_id, pads[a]["x"], pads[a]["y"], pads[b]["x"], pads[b]["y"])
                    continue
                failed.append({"net": net, "from": pts[a], "to": pts[b]})
                continue
            s, v = R.path_to_segments(grid, path, net, (pads[a]["x"], pads[a]["y"]),
                                      (pads[b]["x"], pads[b]["y"]))
            segs_all.extend(s)
            vias_all.extend(v)
            R.mark_path(grid, net_id, path)
    return {"segments": segs_all, "vias": vias_all, "failed": failed, "bridged": bridged,
            "nets": net_names, "grid": {"nx": grid.nx, "ny": grid.ny}}


def main() -> int:
    st_path = sys.argv[1]
    place_path = sys.argv[2]
    dst = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "runs" / "pcb_route_repair.json"
    rounds = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    state = json.loads(Path(st_path).read_text(encoding="utf-8"))
    box = tuple(json.loads(Path(place_path).read_text(encoding="utf-8"))["box"])

    best = R.route(state, box)
    v = violations(best["segments"])
    print(f"基线：段 {len(best['segments'])} 过孔 {len(best['vias'])} 未布 {len(best['failed'])} 违例 {len(v)}")
    best_n = len(v)

    for rnd in range(rounds):
        if not v:
            break
        involved = set()
        walls = []
        for dd, i, j in v:
            s1, s2 = best["segments"][i], best["segments"][j]
            involved.add(s1[0])
            involved.add(s2[0])
            walls.append(((s1[2] + s1[4]) / 2, (s1[3] + s1[5]) / 2))
            walls.append(((s2[2] + s2[4]) / 2, (s2[3] + s2[5]) / 2))
        fixed = [s for s in best["segments"] if s[0] not in involved]
        fixed_v = [s for s in best["vias"] if s[0] not in involved]
        cand = route_subset(state, box, involved, fixed, walls)
        cand["vias"] = cand["vias"] + fixed_v
        # 只对"重新布的网络 + 固定段"做整体检查，避免 fixed 之间历史上就存在的违例互相干扰
        v2 = violations(cand["segments"])
        print(f"第{rnd + 1}轮 拆 {sorted(involved)} → 违例 {len(v2)} 未布 {len(cand['failed'])} 段 {len(cand['segments'])}")
        if len(v2) < best_n:
            best, best_n, v = cand, len(v2), v2
            print("   采纳")
        else:
            print("   不采纳（保留最好一版）")
            if len(v2) >= best_n:
                break

    best["segments"] = R.chamfer(best["segments"])
    v = violations(best["segments"])
    print(f"最终：段 {len(best['segments'])} 过孔 {len(best['vias'])} 未布 {len(best['failed'])} 违例 {len(v)}")
    for dd, i, j in v[:8]:
        s1, s2 = best["segments"][i], best["segments"][j]
        print(f"   剩余 {dd:.1f}mil {s1[0]} vs {s2[0]}")
    dst.write_text(json.dumps(best, ensure_ascii=False), encoding="utf-8")
    print("→", dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
