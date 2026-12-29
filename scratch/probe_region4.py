"""第二次参数穷举：pageId 的确切取值 / schematicName+pageName 组合。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
WS = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))

CODE = """
const P = %s;
const region = {minX: 0, minY: 0, maxX: 1170, maxY: 825};
const variants = {
  names: {schematicName: P.sch, pageName: P.page, region},
  namesProject: {project_uuid: P.proj, schematicName: P.sch, pageName: P.page, region},
  pageId: {pageId: P.pageId, region},
  pageIdProject: {project_uuid: P.proj, pageId: P.pageId, region},
  schId: {schematicId: P.schId, pageId: P.pageId, region}
};
const out = {};
for (const [k, opts] of Object.entries(variants)) {
  try {
    const r = await eda.sch_Document.getElementsInRegion(opts);
    const arr = Array.isArray(r) ? r : (r && (r.items || r.value || r.elements)) || [];
    out[k] = {n: arr.length, raw: JSON.stringify(r).slice(0, 260), sample: arr.slice(0, 2)};
  } catch (e) {
    out[k] = {err: String((e && e.message) || e).slice(0, 200)};
  }
}
return out;
""" % json.dumps(
    {
        "proj": WS["project_uuid"],
        "sch": WS["schematic_name"],
        "schId": WS["schematic_uuid"],
        "page": WS["schematic_page_name"],
        "pageId": WS["schematic_page_uuid"],
    }
)


def main() -> int:
    r = executor.invoke(SID, CODE, timeout_ms=180000)
    val = r.get("value") if r.get("ok") else r
    print(json.dumps(val, ensure_ascii=False, indent=1)[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
