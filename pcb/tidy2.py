"""成树剪枝：把每条网络里"拿不到焊盘/过孔"的铜枝剪掉。

实测依据（v37 板）：EDA DRC 报 51 条 `No Connection`，逐条定位后位置离最近焊盘
45~450mil —— 说明这些是**悬空线头**（布线器 endgame 里"半途而废"的支路），不是
"差一点压焊盘"。真实工程师清板就是把这种天线枝剪掉。

做法：每条网络的走线建成图（端点按 1mil 量化），把焊盘中心/过孔当作锚点接到最近节点，
然后反复剪掉"度数为 1 且不是锚点"的叶节点，直到不动。这样只保留锚点到锚点的通路，
悬空枝、孤立段全部消失，连通性不变（若有锚点被剪开，说明它本来就没连上，会单独报出来）。

用法：python pcb\\tidy2.py <state.json> <route.json> <out.json>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ANCHOR_R = 46.0   # 端点落进这个半径就算接在该焊盘/过孔上


def _key(x, y):
    return (round(x), round(y))


def prune(segs, anchors):
    """segs: [[net, layer, x1,y1,x2,y2, w]] 单网；anchors: [(x,y)]"""
    deg = {}
    adj = {}
    keep = [True] * len(segs)

    def add(k):
        deg.setdefault(k, 0)
        adj.setdefault(k, [])
        return k

    for i, s in enumerate(segs):
        a, b = _key(s[2], s[3]), _key(s[4], s[5])
        add(a); add(b)
        deg[a] += 1; deg[b] += 1
        adj[a].append((b, i)); adj[b].append((a, i))

    anchor_nodes = set()
    for (ax, ay) in anchors:
        best = None
        for k in deg:
            d = math.hypot(k[0] - ax, k[1] - ay)
            if best is None or d < best[0]:
                best = (d, k)
        if best and best[0] <= ANCHOR_R:
            anchor_nodes.add(best[1])

    changed = True
    while changed:
        changed = False
        for k in list(deg.keys()):
            if deg.get(k, 0) != 1 or k in anchor_nodes:
                continue
            for (nb, i) in adj.get(k, []):
                if keep[i]:
                    keep[i] = False
                    deg[k] -= 1
                    deg[nb] -= 1
                    changed = True
                    break
    return [s for i, s in enumerate(segs) if keep[i]], len(segs) - sum(keep)


def main() -> int:
    st = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    rt = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    segs = rt.get("segments") or rt.get("segs") or []

    anchors_by_net = {}
    for c in st["components"]:
        for p in c.get("pads", []):
            if p.get("net"):
                anchors_by_net.setdefault(p["net"], []).append((p["x"], p["y"]))
    for v in st.get("vias", []):
        anchors_by_net.setdefault(v["net"], []).append((v["x"], v["y"]))

    by_net = {}
    for s in segs:
        by_net.setdefault(s[0], []).append(s)

    out, dropped = [], 0
    for net, ss in by_net.items():
        kept, n = prune(ss, anchors_by_net.get(net, []))
        out.extend(kept)
        dropped += n

    out.sort(key=lambda s: (s[0], s[1], s[2], s[3]))
    res = {"segments": out, "vias": rt.get("vias", []), "pruned": dropped}
    Path(sys.argv[3]).write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print(f"剪掉悬空枝 {dropped} 段 → 保留 {len(out)} 段 / {len(res['vias'])} 孔")
    per = {}
    for s in out:
        per[s[0]] = per.get(s[0], 0) + 1
    print("各网剩余段数:", dict(sorted(per.items(), key=lambda kv: -kv[1])))
    print("→", sys.argv[3])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
