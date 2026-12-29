"""诊断：把原理图上所有电源/地符号（net flag）的真实 net 名与坐标打出来。

为什么要看这个：H07 第一轮每步都 ok，但网表把 VBUS 并进了 GND、VCC 并进了 VBAT。
先分清是「旗子名字就没写对」还是「旗子位置重叠互相短接」。

用法：python scratch/diag_flags.py <sid>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "166b9ec3-39e6-4063-a163-b7c27b30066a"

CODE = """
const pid = "86a0659a9e4d44cca9e0c584dc86041e";
// 1) 所有 Power/Ground 类符号
const flags = [];
try {
  const all = await eda.sch_PrimitiveComponent.getAll();
  for (const c of all) {
    const t = String(c.getState_ComponentType ? c.getState_ComponentType() : '');
    if (/flag|Flag|power|Power|ground|Ground/.test(t)) {
      flags.push({
        pid: c.getState_PrimitiveId(),
        type: t,
        net: c.getState_Net ? c.getState_Net() : null,
        x: c.getState_X ? c.getState_X() : null,
        y: c.getState_Y ? c.getState_Y() : null,
      });
    }
  }
} catch (e) { flags.push({ error: String(e && e.message || e) }); }
return flags;
"""


def main() -> int:
    res = executor.invoke(SID, CODE, timeout_ms=90000)
    print("ok=", res.get("ok"), str(res.get("error") or "")[:200])
    vals = res.get("value") or []
    print("flags:", len(vals))
    for v in vals:
        print("  ", json.dumps(v, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
