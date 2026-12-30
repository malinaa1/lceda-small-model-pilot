"""独立复核 EDA 的 No Connection：把每条违例对回焊盘，量"同网铜离它几 mil"。

用途：判断这些"未连接"到底是
  (a) 真没布通（gap 很大），还是
  (b) 端点差几 mil 没压上（gap ≤ 5mil，焊一下就好）。
兼容两种 DRC dump 格式：{items:[...]} 与 {violations:[...]}。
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


def items_of(drc):
    if "items" in drc:
        return [{"o1": v.get("o1"), "et": v.get("et"), "rule": v.get("rule"), "t1": v.get("t1")}
                for v in drc["items"]]
    out = []
    for v in drc.get("violations", []):
        out.append({"o1": v.get("obj1"), "et": v.get("errorType"), "rule": v.get("ruleName"),
                    "t1": v.get("obj1Type")})
    return out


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

    nc = [v for v in items_of(drc) if v["rule"] == "Common" and v["et"] == "No Connection"]
    hit = [v for v in nc if v["o1"] in pad_by_id]
    print(f"DRC No Connection {len(nc)} 条，按 primitiveId 对上焊盘 {len(hit)} 条")

    rows = []
    for v in hit:
        p, ref = pad_by_id[v["o1"]]
        net = p.get("net") or ""
        best = min((seg_dist(p["x"], p["y"], s[2], s[3], s[4], s[5]) for s in segs if s[0] == net),
                   default=1e9)
        rows.append({"ref": ref, "net": net, "xy": (p["x"], p["y"]), "wh": (p.get("w"), p.get("h")),
                     "hole": bool(p.get("hole")), "gap": round(best, 2)})

    buckets = Counter("<=5mil(焊一下)" if r["gap"] <= 5 else "5-30mil" if r["gap"] <= 30 else ">30mil(真没通)"
                      for r in rows)
    print("分档：", dict(buckets))
    for r in sorted(rows, key=lambda r: r["gap"])[:25]:
        print(f"  {str(r['ref']):<4}{r['net']:<8}{str(r['xy']):>20}{str(r['wh']):>13} gap={r['gap']:>7}"
              f"{'  SLOT' if r['hole'] else ''}")
    Path(ROOT / "runs" / "pcb_nc_check.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
