"""把 EDA 报的 "No Connection" 焊盘逐个对回真实焊盘（按 primitiveId，不靠坐标）。

坐标不可靠：实测 DRC 报的 position 和 state 里的 p.x/p.y 有几十 mil 偏移，
而 obj1 是焊盘 primitiveId（= 器件Id + 十六进制序号），是唯一可靠的主键。

输出每个悬空焊盘的：位号 / 网络 / 坐标 / 同网铜离它多远 / 该网络有几段线。
两类悬空必须分开看：
  (a) 完全没有同网铜（布线失败、该网络没布）；
  (b) 有铜但停在焊盘外几 mil（端点没压上铜）。
"""

import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def main():
    st = json.load(open(sys.argv[1], encoding="utf-8"))
    drc = json.load(open(sys.argv[2], encoding="utf-8"))
    rt = json.load(open(sys.argv[3], encoding="utf-8"))
    segs = [list(s) + ([10.0] if len(s) == 6 else []) for s in rt["segments"]]

    pad_by_id = {}
    for c in st["components"]:
        for p in c.get("pads", []):
            if p.get("id"):
                pad_by_id[p["id"]] = (p, c.get("designator"))

    nc = [v for v in drc["items"] if v["rule"] == "Common" and v.get("et") == "No Connection"]
    hit = [v for v in nc if v.get("o1") in pad_by_id]
    print(f"No Connection {len(nc)} 条；按 id 对上 {len(hit)}/{len(nc)}")

    rows = []
    for v in hit:
        p, ref = pad_by_id[v["o1"]]
        net = p.get("net") or ""
        mine = [s for s in segs if s[0] == net]
        best = min(((seg_dist(p["x"], p["y"], s[2], s[3], s[4], s[5]), s) for s in mine),
                   default=(1e9, None))
        rows.append({
            "ref": ref, "net": net, "pad": (p["x"], p["y"]), "wh": (p.get("w"), p.get("h")),
            "hole": bool(p.get("hole")), "layer": p.get("layer"),
            "tracks": len(mine), "gap": round(best[0], 2),
            "drc": (v["x"], v["y"]),
        })

    print("分档：", dict(Counter("<=2mil" if r["gap"] <= 2 else "2-10" if r["gap"] <= 10
                                 else "10-30" if r["gap"] <= 30 else ">30" for r in rows)))
    print(f"{'ref':<5}{'net':<8}{'padxy':>18}{'wxh':>13}{'gap':>8}{'segs':>5}  note")
    for r in sorted(rows, key=lambda r: r["gap"]):
        print(f"{str(r['ref']):<5}{r['net']:<8}{str(r['pad']):>18}{str(r['wh']):>13}"
              f"{r['gap']:>8}{r['tracks']:>5}  {'SLOT' if r['hole'] else ''}")
    Path(ROOT / "runs" / "pcb_nc_pads.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
