"""找真实短接点：把板上每个导线段按"所属网名"列出，再找不同网之间的共点/共线接触。

为什么需要它：网表只告诉你"哪些脚并到一起了"，不告诉你"在哪个坐标并的"。
而 EDA 会把合并后的整簇统一改成一个网名（通常是电源符号驱动的那个），
所以必须回到坐标层，才能定位是哪两笔线在同一个点上接了头。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = sys.argv[1]
TOL = 6

CODE = """
const all = await eda.sch_PrimitiveWire.getAll();
const out = [];
for (const w of all) {
  out.push({ id: w.getState_PrimitiveId(), net: w.getState_Net(), line: w.getState_Line() });
}
const labels = [];
const allLabel = await eda.sch_PrimitiveAttribute.getAll();
return out;
"""


def main() -> int:
    res = executor.invoke(SID, CODE, timeout_ms=60000)
    rows = res.get("value") or []
    segs = []  # (net, a, b, id)
    for r in rows:
        flat = []
        for seg in r.get("line") or []:
            if isinstance(seg, (list, tuple)):
                flat.extend(float(v) for v in seg)
            else:
                flat.append(float(seg))
        net = (r.get("net") or "").strip() or "<none>"
        for i in range(0, len(flat) - 3, 4):
            segs.append((net, (flat[i], flat[i + 1]), (flat[i + 2], flat[i + 3]), r.get("id")))
    print(f"共 {len(rows)} 个导线图元 / {len(segs)} 段")
    nets = sorted({s[0] for s in segs})
    print("网名:", nets)

    def on_seg(pt, a, b):
        if abs(a[0] - b[0]) <= 0.5:
            if abs(pt[0] - a[0]) > 2:
                return False
            lo, hi = sorted((a[1], b[1]))
            return lo - 2 <= pt[1] <= hi + 2
        if abs(a[1] - b[1]) <= 0.5:
            if abs(pt[1] - a[1]) > 2:
                return False
            lo, hi = sorted((a[0], b[0]))
            return lo - 2 <= pt[0] <= hi + 2
        return False

    hits = []
    for i, (n1, a1, b1, id1) in enumerate(segs):
        for n2, a2, b2, id2 in segs[i + 1:]:
            if n1 == n2:
                continue
            for pt in (a1, b1):
                if on_seg(pt, a2, b2):
                    hits.append((pt, n1, id1, n2, id2, a1, b1, a2, b2))
                    break
            else:
                for pt in (a2, b2):
                    if on_seg(pt, a1, b1):
                        hits.append((pt, n2, id2, n1, id1, a2, b2, a1, b1))
                        break

    print(f"不同网在坐标上接触：{len(hits)} 处")
    seen = set()
    for pt, na, ia, nb, ib, a1, b1, a2, b2 in hits:
        key = (round(pt[0]), round(pt[1]), tuple(sorted((na, nb))))
        if key in seen:
            continue
        seen.add(key)
        print(f"  点({pt[0]:.0f},{pt[1]:.0f}) {na}[{a1}->{b1}] 接触 {nb}[{a2}->{b2}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
