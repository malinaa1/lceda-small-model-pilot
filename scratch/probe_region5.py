"""枚举整页元素（含图框外），定位孤儿 NetLabel / NetFlag 的 primitiveId。"""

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
  region: {minX: -200, minY: -200, maxX: 1400, maxY: 1200}
};
const r = await eda.sch_Document.getElementsInRegion(opts);
const arr = Array.isArray(r) ? r : (r && (r.items || r.value || r.elements)) || [];
return arr.map((e) => ({
  id: e.primitiveId || e.id,
  type: e.type,
  net: e.net || (e.props && e.props.net) || null,
  text: e.text || (e.props && e.props.text) || null,
  x: e.x !== undefined ? e.x : (e.position && e.position.x),
  y: e.y !== undefined ? e.y : (e.position && e.position.y),
  line: e.line || null
}));
""" % (
    json.dumps(WS["schematic_name"]),
    json.dumps(WS["schematic_page_name"]),
)


def main() -> int:
    r = executor.invoke(SID, CODE, timeout_ms=120000)
    if not r.get("ok"):
        print(json.dumps(r, ensure_ascii=False)[:800])
        return 1
    arr = r.get("value") or []
    print(f"共 {len(arr)} 个元素")
    by_type: dict[str, int] = {}
    for e in arr:
        by_type[e.get("type") or "?"] = by_type.get(e.get("type") or "?", 0) + 1
    print("类型分布:", json.dumps(by_type, ensure_ascii=False))

    print("\n--- NetLabel / NetFlag / Text ---")
    for e in arr:
        if (e.get("type") or "") not in {"NetLabel", "NetFlag", "Text"}:
            continue
        pos = (e.get("x"), e.get("y")) if e.get("x") is not None else e.get("line")
        print(f"{e.get('type'):9s} id={str(e.get('id'))[:16]:16s} net={str(e.get('net'))[:12]:12s} text={str(e.get('text'))[:16]:16s} at={pos}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
