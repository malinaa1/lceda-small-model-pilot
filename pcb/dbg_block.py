"""定位"布不通"的真因：把栅格地图在失败区域画成 ASCII，看是谁把路封了。

用法: python pcb\\dbg_block.py <state.json> <place.json> <net> <x1> <y1> <x2> <y2>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pcb import route as R  # noqa: E402


def main() -> int:
    st = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    box = tuple(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["box"])
    net = sys.argv[3]
    x1, y1, x2, y2 = (float(v) for v in sys.argv[4:8])

    comps = st["components"]
    net_names = sorted({p["net"] for c in comps for p in R.pads_of(c) if p["net"]})
    nets_map = {n: k + 1 for k, n in enumerate(net_names)}
    g = R.Grid(box)
    R.build_obstacles(g, comps, nets_map)
    net_id = nets_map[net]
    pads = [p for c in comps for p in R.pads_of(c) if p["net"] == net]
    print(f"网 {net} id={net_id} 焊盘 {len(pads)}")
    for p in pads:
        tc = R.terminal_cells(g, p, nets_map)
        print(f"  pad {p['num']:>2s} ({p['x']:.0f},{p['y']:.0f}) w={p.get('w')} h={p.get('h')} layer={p.get('layer')} 出发格 {len(tc)}")
    # 两端的出发格
    pa = min(pads, key=lambda p: (p["x"] - x1) ** 2 + (p["y"] - y1) ** 2)
    pb = min(pads, key=lambda p: (p["x"] - x2) ** 2 + (p["y"] - y2) ** 2)
    ta = R.terminal_cells(g, pa, nets_map)
    tb = R.terminal_cells(g, pb, nets_map)
    pth, cost = R.astar(g, net_id, ta, tb)
    print("astar(strict):", "OK len=%d cost=%.1f" % (len(pth), cost) if pth else "FAIL")
    if pth is None:
        pth2, c2 = R.astar(g, net_id, ta, tb, allow_escape=True)
        print("astar(escape):", "OK len=%d" % len(pth2) if pth2 else "FAIL")

    # 失败区域 ASCII：. 空 / # 封锁(异网) / o 本网 / E 逃逸区
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    ci, cj = g.cell(cx, cy)
    print(f"\n区域中心 ({cx:.0f},{cy:.0f}) 格 ({ci},{cj})  图例: .=空 #=封锁 o=本网可走 *=ownnet已布")
    for j in range(cj + 12, cj - 13, -1):
        row = ""
        for i in range(ci - 26, ci + 27):
            if not (0 <= i < g.nx and 0 <= j < g.ny):
                row += " "
                continue
            if g.blocked[0][i][j]:
                row += "o" if g.owner[0][i][j] == net_id else "#"
            elif g.owner[0][i][j]:
                row += "*"
            else:
                row += "." if not g.escape[0][i][j] else ","
        print(row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
