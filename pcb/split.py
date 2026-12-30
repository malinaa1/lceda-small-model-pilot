"""T 型接头打断器：把"支线端点落在另一条线中间"的地方真正拆成两个顶点。

为什么必须做：EDA 的连通性判定只认**共享顶点**。
我们布出来的 T 型接头（支线端点压在主干中间）在几何上是通的，
但 EDA 眼里主干仍是一整条、支线没接上去，于是逐条报 `Common / No Connection`
（v39 那 51 条全是 CHRG/LBO 这类有分支的信号网）。
真实工程师也会在接头处打断，或者干脆用同一顶点画。

输入输出都是 route json（segments/vias 结构不变），只增段不增孔，可重复执行（幂等）。
"""

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOL = 1.0      # 认为"落在线上"的距离容差（mil）
EPS = 0.4      # 拆分点离端点太近就不拆（避免产生 0.4mil 的碎片段）


def pt_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - x1, py - y1), 0.0
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy)), t


def main():
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src
    rt = json.loads(src.read_text(encoding="utf-8"))
    segs = [list(s) + ([10.0] if len(s) == 6 else []) for s in rt["segments"]]

    bynet = {}
    for i, s in enumerate(segs):
        bynet.setdefault((s[0], s[1]), []).append(i)

    cut = {}          # 段索引 -> 需要在该段上插入的点列表
    added = 0
    for key, idxs in bynet.items():
        for i in idxs:
            a = segs[i]
            for j in idxs:
                if i == j:
                    continue
                b = segs[j]
                for (px, py) in ((b[2], b[3]), (b[4], b[5])):
                    d, t = pt_seg(px, py, a[2], a[3], a[4], a[5])
                    if d > TOL:
                        continue
                    L = math.hypot(a[4] - a[2], a[5] - a[3])
                    if t * L <= EPS or (1 - t) * L <= EPS:
                        continue          # 已经落在端点附近，不需要拆
                    cut.setdefault(i, []).append((px, py, t))

    out = []
    for i, s in enumerate(segs):
        pts = cut.get(i)
        if not pts:
            out.append(tuple(s))
            continue
        # 按参数 t 排序 + 去重（同一位置只拆一次）
        uniq = []
        for px, py, t in sorted(pts, key=lambda v: v[2]):
            if uniq and abs(t - uniq[-1][2]) < 1e-6:
                continue
            uniq.append((px, py, t))
        prev = (s[2], s[3])
        for px, py, _t in uniq:
            out.append((s[0], s[1], prev[0], prev[1], px, py, s[6]))
            prev = (px, py)
            added += 1
        out.append((s[0], s[1], prev[0], prev[1], s[4], s[5], s[6]))

    rt["segments"] = [list(s) for s in out]
    rt["welded"] = {"splits": added, "segmentsBefore": len(segs), "segmentsAfter": len(out)}
    dst.write_text(json.dumps(rt, ensure_ascii=False), encoding="utf-8")
    print(f"T 型接头拆分 {added} 处：段 {len(segs)} → {len(out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
