"""探测 Power / Ground 网络符号的连接点几何：放置点与 bbox 的关系。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"

CODE = """
const out = [];
for (const [style, x, y] of [['Power', 300, 300], ['Ground', 300, 380]]) {
  const flag = await eda.sch_PrimitiveComponent.createNetFlag(style, 'PROBE_' + style, x, y, 0, false);
  const id = flag.getState_PrimitiveId();
  const proto = Object.getOwnPropertyNames(Object.getPrototypeOf(flag)).filter(n => /state|connect|pin|point/i.test(n));
  let bbox = null;
  try { bbox = await eda.sch_Primitive.getPrimitivesBBox([id]); } catch (e) { bbox = 'ERR:' + String(e.message || e).slice(0, 120); }
  out.push({style, id, placed: [flag.getState_X(), flag.getState_Y()], bbox, getters: proto});
}
return out;
"""


def main() -> int:
    r = executor.invoke(SID, CODE, timeout_ms=120000)
    for it in r.get("value") or []:
        print(it.get("style"), "placed=", it.get("placed"), "bbox=", json.dumps(it.get("bbox")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
