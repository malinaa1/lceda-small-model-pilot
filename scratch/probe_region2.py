"""穷举 getElementsInRegion 的可用调用形式：region 结构 x identity 组合 x types。

目标：枚举出图框外孤儿 NetLabel / NetFlag 的 primitiveId，以便删掉。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
WS = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))

identity = {
    "pageId": WS["schematic_page_uuid"],
    "schematicName": WS["schematic_name"],
    "pageName": WS["schematic_page_name"],
}

CODE = """
const IDENT = %s;
const AREAS = {
  full: {left: 0, right: 1170, top: 825, bottom: 0},
  linkZone: {left: 150, right: 400, top: 480, bottom: 300},
  topZone: {left: 900, right: 1170, top: 1060, bottom: 900}
};
const REGION_SHAPES = {
  minmax: (a) => ({minX: a.left, minY: a.bottom, maxX: a.right, maxY: a.top}),
  minmaxTypes: (a) => ({minX: a.left, minY: a.bottom, maxX: a.right, maxY: a.top})
};
const out = [];
for (const [rk, mk] of Object.entries(REGION_SHAPES)) {
  for (const [ak, area] of Object.entries(AREAS)) {
    for (const withIdent of [false, true]) {
      const opts = {region: mk(area)};
      if (rk === "minmaxTypes") opts.types = ["NetLabel", "NetFlag"];
      if (withIdent) Object.assign(opts, IDENT);
      let rec = {region: rk, area: ak, ident: withIdent};
      try {
        const r = await eda.sch_Document.getElementsInRegion(opts);
        const arr = Array.isArray(r) ? r : (r && r.items) || (r && r.value) || [];
        rec.n = arr.length;
        rec.ok = !!(r && r.ok !== false);
        rec.rawKeys = r && typeof r === "object" ? Object.keys(r) : typeof r;
        rec.raw = JSON.stringify(r).slice(0, 300);
        if (arr.length) rec.sample = arr.slice(0, 4);
      } catch (e) {
        rec.err = String((e && e.message) || e).slice(0, 160);
      }
      out.push(rec);
    }
  }
}
return out;
""" % json.dumps(identity, ensure_ascii=False)


def main() -> int:
    r = executor.invoke(SID, CODE, timeout_ms=180000)
    if not r.get("ok"):
        print(json.dumps(r, ensure_ascii=False)[:800])
        return 1
    val = r.get("value")
    rows = val if isinstance(val, list) else (val or {}).get("value") or []
    hits = []
    for rec in rows:
        n = rec.get("n")
        print(f"region={rec.get('region'):9s} area={rec.get('area'):8s} ident={rec.get('ident')} n={n} {rec.get('err') or ''}")
        if n:
            hits.append(rec)
    if hits:
        print("\n首次命中样本:")
        print(json.dumps(hits[0], ensure_ascii=False, indent=1)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
