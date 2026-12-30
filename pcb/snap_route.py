"""布线收尾：端点吸附。
EDA 的连通判定要求铜的端点严格重合（或落在焊盘中心），
自研布线器把每段画成独立 primitive，端点差 0.x mil 就会报 No Connection。
本脚本：
  1) 每段端点若在 22mil 内且有同网络焊盘中心 -> 吸到焊盘中心；
  2) 同网络同层、距离 < 2mil 的端点做聚类，统一到同一个坐标；
  3) 与原坐标相同的段保持不变，避免无意义抖动。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SNAP_PAD = 22.0
SNAP_PEER = 2.0


def main(state_file: str, route_file: str, out_file: str) -> None:
    st = json.loads(Path(state_file).read_text(encoding="utf-8"))
    rt = json.loads(Path(route_file).read_text(encoding="utf-8"))

    pads_by_net: dict[str, list[tuple[float, float]]] = {}
    for c in st["components"]:
        for p in c["pads"]:
            net = p.get("net") or ""
            if not net:
                continue
            pads_by_net.setdefault(net, []).append((p["x"], p["y"]))

    segs = [list(s) for s in rt["segments"]]
    vias = [list(v) for v in rt.get("vias", [])]
    via_pts = [(v[1], v[2]) for v in vias] if vias and len(vias[0]) >= 3 else []

    # 端点表：(net, layer, x, y, seg_idx, which)
    ends = []
    for i, s in enumerate(segs):
        ends.append([s[0], s[1], float(s[2]), float(s[3]), i, 0])
        ends.append([s[0], s[1], float(s[4]), float(s[5]), i, 1])

    snapped_pad = 0
    for e in ends:
        net, _layer, x, y = e[0], e[1], e[2], e[3]
        best = None
        bestd = SNAP_PAD
        for px, py in pads_by_net.get(net, []):
            d = ((px - x) ** 2 + (py - y) ** 2) ** 0.5
            if d < bestd:
                best, bestd = (px, py), d
        if best:
            e[2], e[3] = best
            snapped_pad += 1
    for e in ends:
        net, _layer, x, y = e[0], e[1], e[2], e[3]
        best = None
        bestd = SNAP_PAD
        for vx, vy in via_pts:
            d = ((vx - x) ** 2 + (vy - y) ** 2) ** 0.5
            if d < bestd:
                best, bestd = (vx, vy), d
        if best:
            e[2], e[3] = best

    # 同网络同层端点聚类
    groups: dict[tuple[str, int], list[list]] = {}
    for e in ends:
        groups.setdefault((e[0], int(e[1])), []).append(e)
    snapped_peer = 0
    for _key, lst in groups.items():
        used = [False] * len(lst)
        for i, a in enumerate(lst):
            if used[i]:
                continue
            cluster = [a]
            used[i] = True
            for j in range(i + 1, len(lst)):
                if used[j]:
                    continue
                b = lst[j]
                if abs(a[2] - b[2]) <= SNAP_PEER and abs(a[3] - b[3]) <= SNAP_PEER:
                    cluster.append(b)
                    used[j] = True
            if len(cluster) > 1:
                cx = round(sum(c[2] for c in cluster) / len(cluster), 1)
                cy = round(sum(c[3] for c in cluster) / len(cluster), 1)
                for c in cluster:
                    if abs(c[2] - cx) > 1e-9 or abs(c[3] - cy) > 1e-9:
                        snapped_peer += 1
                    c[2], c[3] = cx, cy

    for e in ends:
        s = segs[e[4]]
        if e[5] == 0:
            s[2], s[3] = e[2], e[3]
        else:
            s[4], s[5] = e[2], e[3]

    # 丢掉退化段
    keep = [s for s in segs if abs(s[2] - s[4]) > 1e-6 or abs(s[3] - s[5]) > 1e-6]
    dropped = len(segs) - len(keep)
    rt["segments"] = keep
    Path(out_file).write_text(json.dumps(rt, ensure_ascii=False), encoding="utf-8")
    print(f"段 {len(segs)} -> {len(keep)}（退化 {dropped}）")
    print(f"吸到焊盘/过孔的端点 {snapped_pad}，相互聚类修正 {snapped_peer}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
