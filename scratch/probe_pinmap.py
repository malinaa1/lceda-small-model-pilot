"""打印 read_schematic_netlist 的原始 pinInfoMap，看 EDA 对每个引脚判的 net。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"


def main() -> int:
    raw = executor.execute_action("read_schematic_netlist", {}, SID)
    val = raw.get("value") if isinstance(raw.get("value"), dict) else {}
    print("ok=", raw.get("ok"), "value keys=", list(val.keys())[:10])
    text = val.get("netlist") or raw.get("netlist") or "{}"
    if isinstance(text, dict):
        data = text
    else:
        data = json.loads(text)
    comps = data.get("components") or {}
    print("components:", len(comps))
    for cid, comp in comps.items():
        props = comp.get("props") or {}
        des = props.get("Designator")
        if des not in {"C1", "C2", "C3", "U1", "R1", "R3", "D1", "D2"}:
            continue
        print(f"\n=== {des} (id={str(cid)[:14]}) ===")
        for num, info in (comp.get("pinInfoMap") or {}).items():
            keep = {k: v for k, v in info.items() if k != "net"}
            print(f"  pin {num}: net={info.get('net')!r}  {json.dumps(keep, ensure_ascii=False)[:200]}")
    print("\n--- top-level keys ---", list(data.keys()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
