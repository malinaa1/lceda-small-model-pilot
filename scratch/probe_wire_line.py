"""打印指定网络的 Wire 原始 line 数组（不改任何东西，只看数据）。

用途：定位 diagonal_wire。layout_check 只给数量，probe_l2_06 会把 line 按 4 数切段，
对顶点数 >2 的 Wire 会产生误导性结果。这里原样打印，并同时按"顶点序列"和"段序列"
两种解读各算一次，看哪一种能自洽。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "0a0b8064-6aae-4bf9-a969-653627350b05"
WANT = sys.argv[2] if len(sys.argv) > 2 else "TAP1F"
WS = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))

CODE = """
const opts = {
  schematicName: %s,
  pageName: %s,
  region: {minX: 0, minY: 0, maxX: 1170, maxY: 825}
};
const r = await eda.sch_Document.getElementsInRegion(opts);
const arr = Array.isArray(r) ? r : (r && (r.items || r.value || r.elements)) || [];
const out = [];
for (const e of arr) {
  if ((e.type || '') !== 'Wire') continue;
  out.push({id: e.primitiveId || e.id, net: e.net || null, line: e.line || null});
}
return out;
""" % (json.dumps(WS["schematic_name"]), json.dumps(WS["schematic_page_name"]))

r = executor.invoke(SID, CODE, timeout_ms=120000)
arr = r.get("value") or []
print(f"Wire 图元 {len(arr)} 个\n")

for e in arr:
    if (e.get("net") or "") != WANT:
        continue
    ln = e.get("line") or []
    flat = []
    for v in ln:
        if isinstance(v, list):
            flat.extend(v)
        else:
            flat.append(v)
    print(f"--- id={str(e.get('id'))[:14]} net={e.get('net')}  {len(flat)} 个数")
    print(f"    line = {flat}")
    print(f"    按顶点序列解读: {[ (flat[i], flat[i+1]) for i in range(0, len(flat)-1, 2) ]}")
    print(f"    按4数段解读:    {[ (flat[i],flat[i+1],flat[i+2],flat[i+3]) for i in range(0, len(flat)-3, 4) ]}")
    print()
