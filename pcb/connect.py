"""离线连通性裁判：把铜箔栅格化后做并查集，判定每网是否真的连成一片。

为什么要它：EDA 的 getRatlines 是分页的（items/hasMore/total），且飞线数量不等于
"物理没连上"；布线器自己的 failed 计数也不可信。这里用几何真值独立算一遍。

对外接口：
    analyze(st, step=2.5) -> dict     # st 是 pcb/state.py 的 dump 结构（含 pads 绝对坐标）
CLI:
    python pcb\\connect.py runs\\pcb_state_v7c.json [--step 2.5] [--json runs/pcb_connect.json]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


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


def _raster(grid, net, layer, x1, y1, x2, y2, w, step):
    half = w / 2.0
    length = math.hypot(x2 - x1, y2 - y1)
    n = max(1, int(length / step) + 1)
    r = max(1, int(half / step))
    for i in range(n + 1):
        t = i / n
        cx = x1 + (x2 - x1) * t
        cy = y1 + (y2 - y1) * t
        ix, iy = int(round(cx / step)), int(round(cy / step))
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    grid.setdefault((layer, ix + dx, iy + dy), set()).add(net)


def pads_of(st):
    out = []
    for c in st["components"]:
        for p in c["pads"]:
            out.append(
                {
                    "des": c["designator"],
                    "num": p["num"],
                    "key": f"{c['designator']}.{p['num']}",
                    "net": p.get("net"),
                    "x": p["x"],
                    "y": p["y"],
                    "w": p["w"],
                    "h": p["h"],
                    "layer": p.get("layer"),
                    "half": max(p["w"], p["h"]) / 2.0,
                }
            )
    return out


def analyze(st, step=2.5):
    tracks = st["tracks"]
    vias = st["vias"]
    pads = pads_of(st)

    grid = {}
    for p in pads:
        if not p["net"]:
            continue
        d = max(p["w"], p["h"])
        layer = p.get("layer")
        lays = [1, 2] if layer == 12 else [layer if layer in (1, 2) else 1]
        for L in lays:
            _raster(grid, p["net"], L, p["x"], p["y"], p["x"], p["y"], d, step)

    for t in tracks:
        _raster(grid, t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"],
                t.get("w", 10), step)

    via_cells = []
    for v in vias:
        d = v.get("d", 24)
        _raster(grid, v["net"], 1, v["x"], v["y"], v["x"], v["y"], d, step)
        _raster(grid, v["net"], 2, v["x"], v["y"], v["x"], v["y"], d, step)
        via_cells.append((int(round(v["x"] / step)), int(round(v["y"] / step))))

    uf = UF()
    cell_of = {}
    for (L, ix, iy), nets in grid.items():
        for net in nets:
            cell_of[(net, L, ix, iy)] = f"{net}|cell:{L}:{ix}:{iy}"
    for key in cell_of.values():
        uf.find(key)

    shorts = [[L, ix, iy, sorted(nets)] for (L, ix, iy), nets in grid.items() if len(nets) > 1]

    for (L, ix, iy), nets in grid.items():
        for net in nets:
            a = cell_of[(net, L, ix, iy)]
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                b = cell_of.get((net, L, ix + dx, iy + dy))
                if b:
                    uf.union(a, b)

    nets_all = {n for nets in grid.values() for n in nets}
    for net in nets_all:
        for (ix, iy) in via_cells:
            a = cell_of.get((net, 1, ix, iy))
            b = cell_of.get((net, 2, ix, iy))
            if a and b:
                uf.union(a, b)

    # 焊盘 → 落在哪些铜块上
    report = {}
    for p in pads:
        net = p["net"]
        if not net:
            continue
        span = int(p["half"] / step) + 2
        base = [1, 2] if p.get("layer") == 12 else [p["layer"] if p.get("layer") in (1, 2) else 1]
        roots = set()
        cx, cy = int(round(p["x"] / step)), int(round(p["y"] / step))
        for L in base:
            for dx in range(-span, span + 1):
                for dy in range(-span, span + 1):
                    g = cell_of.get((net, L, cx + dx, cy + dy))
                    if g:
                        roots.add(uf.find(g))
        report.setdefault(net, []).append((p["key"], roots))

    summary, disconnected = {}, {}
    for net, rows in report.items():
        puf = UF()
        root_owner = {}
        for key, roots in rows:
            puf.find(key)
            for r in roots:
                if r in root_owner:
                    puf.union(root_owner[r], key)
                else:
                    root_owner[r] = key
        islands = {}
        for key, _roots in rows:
            islands.setdefault(puf.find(key), []).append(key)
        floating = [k for k, roots in rows if not roots]
        summary[net] = {
            "pads": len(rows),
            "islands": len(islands),
            "not_on_copper": len(floating),
            "isolated": floating[:8],
        }
        if len(islands) > 1:
            disconnected[net] = [sorted(v) for v in islands.values()]

    return {
        "step": step,
        "pads": len(pads),
        "tracks": len(tracks),
        "vias": len(vias),
        "shorts_cells": len(shorts),
        "shorts_sample": shorts[:6],
        "nets": summary,
        "disconnected": disconnected,
        "total_floating": sum(v["not_on_copper"] for v in summary.values()),
        "disconnected_nets": len(disconnected),
        "islands": sum(len(v) for v in disconnected.values()),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("state")
    ap.add_argument("--step", type=float, default=2.5)
    ap.add_argument("--json", default="runs/pcb_connect.json")
    args = ap.parse_args()
    st = json.loads(Path(args.state).read_text(encoding="utf-8"))
    out = analyze(st, args.step)
    Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"焊盘 {out['pads']} / 走线 {out['tracks']} / 过孔 {out['vias']}  栅格 {out['step']}mil")
    print(f"悬空焊盘 {out['total_floating']} / 短路嫌疑格 {out['shorts_cells']}")
    print(f"物理未连通网络 {out['disconnected_nets']}  岛数 {out['islands']}")
    for net, groups in sorted(out["disconnected"].items()):
        print(f"   {net:8s} {len(groups)} 岛: " + " | ".join(",".join(g[:6]) for g in groups))
    return 0 if not out["disconnected"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
