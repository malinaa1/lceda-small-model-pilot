"""L2_06 现场勘查：把整页 Wire 的段坐标和 NetLabel 位置全打出来，定位 U1.2 被改成 VIN5V 的几何原因。

不猜。只看数据。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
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
  const id = e.primitiveId || e.id;
  const t = e.type || '';
  const rec = {id, type: t};
  if (t === 'NetLabel' || t === 'NetFlag') {
    rec.net = e.net || (e.props && e.props.net) || null;
    rec.text = e.text || (e.props && e.props.text) || null;
    rec.x = e.x !== undefined ? e.x : (e.position && e.position.x);
    rec.y = e.y !== undefined ? e.y : (e.position && e.position.y);
  }
  if (t === 'Wire') {
    rec.line = e.line || null;
    rec.net = e.net || null;
  }
  if (t === 'Component') {
    rec.designator = e.designator || (e.props && e.props.designator) || null;
    rec.x = e.x !== undefined ? e.x : (e.position && e.position.x);
    rec.y = e.y !== undefined ? e.y : (e.position && e.position.y);
  }
  out.push(rec);
}
return out;
""" % (json.dumps(WS["schematic_name"]), json.dumps(WS["schematic_page_name"]))


def main() -> int:
    r = executor.invoke(SID, CODE, timeout_ms=120000)
    if not r.get("ok"):
        print(json.dumps(r, ensure_ascii=False)[:900])
        return 1
    arr = r.get("value") or []
    print(f"共 {len(arr)} 个元素\n")

    print("=== 器件 ===")
    for e in arr:
        if e.get("type") == "Component":
            print(f"{str(e.get('designator')):6s} @ ({e.get('x')},{e.get('y')})")

    print("\n=== 导线（拆成段）===")
    segs = []
    for e in arr:
        if e.get("type") != "Wire":
            continue
        ln = e.get("line") or []
        flat = []
        for v in ln:
            if isinstance(v, list):
                flat.extend(v)
            else:
                flat.append(v)
        i = 0
        while i + 3 < len(flat):
            segs.append(((flat[i], flat[i + 1]), (flat[i + 2], flat[i + 3]), e.get("net")))
            i += 4
        if i < len(flat):
            segs.append(("TAIL", tuple(flat[i:]), e.get("net")))
    for a, b, net in sorted(segs, key=lambda s: (s[0][1] if isinstance(s[0], tuple) else 0, s[0][0] if isinstance(s[0], tuple) else 0)):
        print(f"  {str(a):22s} -> {str(b):22s} net={net}")

    print("\n=== 网络标签/电源符号 ===")
    for e in arr:
        if e.get("type") in {"NetLabel", "NetFlag"}:
            print(f"  {e['type']:8s} net={str(e.get('net'))[:10]:10s} text={str(e.get('text'))[:12]:12s} at=({e.get('x')},{e.get('y')}) id={str(e.get('id'))[:12]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
