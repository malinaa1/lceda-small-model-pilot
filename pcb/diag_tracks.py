"""诊断：写回的走线是否真的落在焊盘上（飞线 52 条的根因）。

比对 3 件事：
1. route 计划里的段端点 vs state 回读的段端点（写回是否保真）
2. 每段端点与最近焊盘中心距离（是否整体偏移/单位换算错）
3. 每网段端点是否覆盖该网所有焊盘
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import geom  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


st = load(sys.argv[1])
rt = load(sys.argv[2])
pl = load(sys.argv[3])

tracks = st["tracks"]
plan = rt.get("segments") or rt.get("tracks") or []

print(f"state tracks={len(tracks)}  route plan segs={len(plan)}")
if plan:
    s0 = plan[0]
    print("plan[0] keys:", list(s0.keys()))
print("state[0] keys:", list(tracks[0].keys()) if tracks else None)
if tracks:
    t = tracks[0]
    print("state[0]:", {k: t[k] for k in list(t)[:8]})
if plan:
    print("plan[0]:", plan[0])

# 焊盘真值
pads = []
for c in pl["components"]:
    for p in c["pads"]:
        pads.append((c["des"], p))

# state 里是否带焊盘？用 state 的 pads 更真
spads = []
for item in st.get("pads", []):
    spads.append(item)
print("state pads:", len(spads), spads[:2] if spads else None)

# 端点到最近焊盘距离分布
dists = []
for t in tracks:
    for key in ("x1", "x2"):
        pass
    pts = []
    if all(k in t for k in ("x1", "y1", "x2", "y2")):
        pts = [(t["x1"], t["y1"]), (t["x2"], t["y2"])]
    if pts and spads:
        for (x, y) in pts:
            best = min(
                (math.hypot(x - sp["x"], y - sp["y"]), sp.get("net"), sp.get("num"))
                for sp in spads
            )
            dists.append(best[0])
if dists:
    dists.sort()
    n = len(dists)
    print(f"track端点-最近焊盘: min={dists[0]:.2f} p25={dists[n//4]:.2f} "
          f"med={dists[n//2]:.2f} p75={dists[3*n//4]:.2f} max={dists[-1]:.2f}")
