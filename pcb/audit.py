"""离线连通性审计：找出每个悬空端点，并量出它离最近同网铜有多远。

EDA 的 DRC 只告诉我们"Track 没连上"，不告诉差几 mil、差在哪。这里自己算：
一条段两个端点，要么落在同网焊盘矩形内，要么和同网另一条段的端点重合/压在线上。
两样都不满足的就是悬空端点 —— 也就是 DRC 里 Common/Track、Common/SMD Pad 的来源。
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pads_of(c):
    return [p for p in c.get("pads", []) if p.get("net")]


def in_pad(px, py, p, tol=1.0):
    w = p.get("w") or 30.0
    h = p.get("h") or 30.0
    if (p.get("shape") or "RECT") == "ELLIPSE":
        return math.hypot((px - p["x"]) / (w / 2), (py - p["y"]) / (h / 2)) <= 1 + tol / max(w, h)
    return abs(px - p["x"]) <= w / 2 + tol and abs(py - p["y"]) <= h / 2 + tol


def seg_dist(px, py, s):
    x1, y1, x2, y2 = s
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def main():
    st = json.load(open(sys.argv[1], encoding="utf-8"))
    rt = json.load(open(sys.argv[2], encoding="utf-8"))
    segs = [list(s) + ([10.0] if len(s) == 6 else []) for s in rt["segments"]]
    pads = [(p, c.get("designator") or c.get("ref") or "?") for c in st["components"] for p in pads_of(c)]
    bynet = {}
    for s in segs:
        bynet.setdefault(s[0], []).append(s)

    dangling = []
    for net, lst in bynet.items():
        for i, s in enumerate(lst):
            for end, (px, py) in ((0, (s[2], s[3])), (1, (s[4], s[5]))):
                # 1) 落在同网焊盘铜上？
                if any(p["net"] == net and in_pad(px, py, p) for p, _ in pads):
                    continue
                # 2) 压在同网别的段上？
                ok = False
                best = 1e9
                for j, o in enumerate(lst):
                    if j == i:
                        continue
                    d = seg_dist(px, py, o[2:6])
                    best = min(best, d)
                    if d <= s[6] / 2 + o[6] / 2:
                        ok = True
                        break
                if not ok:
                    # 最近的同网焊盘差多少
                    near = min(((math.hypot(px - p["x"], py - p["y"]), ref, p) for p, ref in pads if p["net"] == net),
                               default=(1e9, "?", {}))
                    dangling.append({"net": net, "x": px, "y": py, "gap_track": round(best, 1),
                                     "gap_pad": round(near[0], 1), "near": near[1],
                                     "pad_wh": (near[2].get("w"), near[2].get("h"))})

    print(f"段 {len(segs)}  悬空端点 {len(dangling)}")
    for d in sorted(dangling, key=lambda v: v["gap_pad"])[:25]:
        print(f"  {d['net']:<8} ({d['x']:>7.1f},{d['y']:>8.1f})  距同网焊盘 {d['gap_pad']:>6.1f}mil "
              f"({d['near']} {d['pad_wh']})  距同网线 {d['gap_track']:.1f}")
    Path(ROOT / "runs" / "pcb_dangling.json").write_text(json.dumps(dangling, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
