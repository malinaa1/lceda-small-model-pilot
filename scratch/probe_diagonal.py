"""找出所有非 0/90 度的导线段（diagonal 定位器）。

layout_check 只报 diagonal_wire 的数量，不给坐标。这里直接枚举整页 Wire，
按 4 数一段拆开后算角度，把不是 0/90 的段全部列出来。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "0a0b8064-6aae-4bf9-a969-653627350b05"
WS = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))
PROJ = WS["team_uuid"]

CODE = """
(async () => {
  const P = {projectId: "%PROJ%", schematicName: %SCH%, pageName: %PAGE%};
  const D = eda.sch_Document, W = eda.sch_PrimitiveWire;
  const el = await D.getElementsInRegion({...P, region: {minX: 0, minY: 0, maxX: 1200, maxY: 850}});
  const items = el && (el.value || el) || [];
  const out = [];
  for (const it of items) {
    const id = it.primitiveId || it.id;
    if (!id) continue;
    let t = null;
    try { const r = await eda.sch_Primitive.getPrimitiveTypeByPrimitiveId(id); t = r && (r.value || r); } catch (e) {}
    const ts = String(t || "").toUpperCase();
    if (!ts.includes("WIRE")) continue;
    let d = null;
    try { const r = await W.getPrimitiveByPrimitiveId(id); d = r && (r.value || r); } catch (e) {}
    out.push({id, type: ts, raw: d});
  }
  return {ok: true, value: out};
})()
"""

CODE = (CODE.replace("%PROJ%", PROJ)
            .replace("%SCH%", json.dumps(WS["schematic_name"]))
            .replace("%PAGE%", json.dumps(WS["schematic_page_name"])))

res = executor.invoke(SID, CODE, timeout_ms=120000)
val = res.get("value") if isinstance(res.get("value"), dict) else {}
wires = val.get("value") or []
print(f"Wire 图元 {len(wires)} 个")


def segments_of(raw):
    """嘉立创 line 是每 4 个数一段的段列表：(x1,y1,x2,y2, x3,y3,x4,y4, ...)"""
    nums = [n for n in raw if isinstance(n, (int, float))]
    segs = []
    for i in range(0, len(nums) - 3, 4):
        segs.append((nums[i], nums[i + 1], nums[i + 2], nums[i + 3]))
    return segs


bad = []
allsegs = []
for w in wires:
    raw = w.get("raw")
    segs = segments_of(raw) if isinstance(raw, list) else []
    for (x1, y1, x2, y2) in segs:
        dx, dy = x2 - x1, y2 - y1
        if abs(dx) < 0.5 or abs(dy) < 0.5:
            ang = 0 if abs(dy) < 0.5 else 90
        else:
            import math
            ang = math.degrees(math.atan2(dy, dx)) % 180
        allsegs.append((x1, y1, x2, y2, ang))
        if abs(dx) > 0.5 and abs(dy) > 0.5:
            bad.append((x1, y1, x2, y2, round(ang, 1), w.get("id")))

print(f"总段数 {len(allsegs)}")
if bad:
    print("\n非正交段:")
    for b in bad:
        print(f"  ({b[0]},{b[1]})->({b[2]},{b[3]})  angle={b[4]}  wireId={b[5]}")
else:
    print("无非正交段——diagonal_wire 可能是把器件图形里的斜线算进来了")

# 顺便把超短段（<3）也列出来，EDA 合并会留下这些碎片
tiny = [s for s in allsegs if abs(s[2] - s[0]) + abs(s[3] - s[1]) < 3]
if tiny:
    print(f"\n超短段 {len(tiny)} 条:")
    for t in tiny[:10]:
        print(f"  ({t[0]},{t[1]})->({t[2]},{t[3]})")
