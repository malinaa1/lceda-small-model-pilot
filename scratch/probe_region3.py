"""打印 getElementsInRegion 的原始返回结构（已确认参数名：pageId + region.minX/minY/maxX/maxY）。"""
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
  pageId: %s,
  region: {minX: 0, minY: 0, maxX: 1170, maxY: 825}
};
const r = await eda.sch_Document.getElementsInRegion(opts);
return {
  kind: Array.isArray(r) ? "array" : typeof r,
  keys: (r && typeof r === "object") ? Object.keys(r) : null,
  raw: JSON.stringify(r).slice(0, 1200)
};
""" % json.dumps(WS["schematic_page_uuid"])


def main() -> int:
    r = executor.invoke(SID, CODE, timeout_ms=120000)
    print(json.dumps(r, ensure_ascii=False, indent=1)[:2600])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
