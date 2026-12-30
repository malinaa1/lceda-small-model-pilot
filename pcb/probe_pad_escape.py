"""探针：为什么某个焊盘布不出去。打印焊盘的出发格 + A* 结果。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from pcb import route as R  # noqa: E402

st = json.loads(Path("runs/pcb_state_v7c.json").read_text(encoding="utf-8"))
box = tuple(json.loads(Path("runs/pcb_place_v7.json").read_text(encoding="utf-8"))["box"])
nets = sorted({p["net"] for c in st["components"] for p in R.pads_of(c) if p["net"]})
nm = {n: k + 1 for k, n in enumerate(nets)}
g = R.Grid(box)
R.build_obstacles(g, st["components"], nm)

pads = {}
for c in st["components"]:
    for p in R.pads_of(c):
        pads[c["designator"] + "." + p["num"]] = (p, c)

want = sys.argv[1:] or ["U3.1", "U3.2", "U3.3"]
for k in want:
    if k not in pads:
        continue
    p, c = pads[k]
    print(f"{k} net={p['net']} xy=({p['x']:.1f},{p['y']:.1f}) wh=({p.get('w')},{p.get('h')}) layer={p.get('layer')}")
    t = R.terminal_cells(g, p, nm)
    for L, i, j in t:
        x, y = g.xy(i, j)
        print(f"   term L{L} ({x:.0f},{y:.0f}) blocked={g.blocked[L-1][i][j]} owner={g.owner[L-1][i][j]}")

# 拿两个端子试布一条
if len(want) >= 2 and want[0] in pads and want[1] in pads:
    a, b = pads[want[0]][0], pads[want[1]][0]
    tid = nm[a["net"]]
    ta, tb = R.terminal_cells(g, a, nm), R.terminal_cells(g, b, nm)
    print("A*:", want[0], "->", want[1], "net", a["net"])
    path, cost = R.astar(g, tid, ta, tb)
    print("   path:", None if path is None else len(path), "cost", cost)
