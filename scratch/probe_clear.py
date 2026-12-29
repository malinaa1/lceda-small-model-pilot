"""清板真实行为核查：清前器件数、清后器件数、残留图元类型分布。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from actions import layout_check  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"


def snapshot(tag):
    els = layout_check.collect(SID)
    by_type = {}
    for e in els:
        by_type[str(e.get("type"))] = by_type.get(str(e.get("type")), 0) + 1
    comps = (executor.execute_action("get_schematic_components", {}, SID).get("value") or {}).get("items") or []
    des = sorted({(c.get("designator") or "").strip() for c in comps if c.get("designator")})
    print(f"{tag}: elements={len(els)} 类型={json.dumps(by_type, ensure_ascii=False)}")
    print(f"   器件 {len(comps)} 个: {des}")
    return len(comps), by_type


def main() -> int:
    snapshot("清板前")
    r = clear_schematic(SID)
    print("clear_schematic 返回:", json.dumps(r, ensure_ascii=False))
    import time
    time.sleep(1.5)
    n, bt = snapshot("清板后 1.5s")
    if n:
        time.sleep(2.0)
        snapshot("清板后 3.5s（再等等看是否异步生效）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
