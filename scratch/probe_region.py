"""探测 SCH_Document.getElementsInRegion 的用法与返回结构。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"

CODE = """
const regions = {
  devices: {left:200, right:1000, top:760, bottom:400},
  linkZone: {left:150, right:380, top:470, bottom:330},
  topZone: {left:950, right:1170, top:1060, bottom:930}
};
const out = {};
for (const [k, region] of Object.entries(regions)) {
  try {
    const r = await eda.sch_Document.getElementsInRegion({region});
    const arr = Array.isArray(r) ? r : (r && r.items) || [];
    out[k] = {n: arr.length, keys: arr[0] ? Object.keys(arr[0]) : [], sample: arr.slice(0, 3)};
  } catch (e) {
    out[k] = {err: String((e && e.message) || e).slice(0, 200)};
  }
}
return out;
"""


def main() -> int:
    r = executor.invoke(SID, CODE, timeout_ms=120000)
    print(json.dumps(r, ensure_ascii=False, indent=1)[:2500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
