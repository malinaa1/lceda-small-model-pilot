"""对当前已画好的页面只做验收（不重画、不清板），并规避 read_schematic_netlist 的读回抖动。"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval import model_eval as me  # noqa: E402


def read_netlist(expect_min: int = 14, tries: int = 6) -> dict[str, str]:
    """读网表，直到引脚数达到 expect_min，规避 EDA 读回延迟/空快照。"""
    best: dict[str, str] = {}
    for i in range(tries):
        nets = me._netlist_pins(SID)
        if len(nets) > len(best):
            best = nets
        if len(nets) >= expect_min:
            return nets
        time.sleep(1.2)
    return best


SID = "0a0b8064-6aae-4bf9-a969-653627350b05"


def main() -> int:
    nets = read_netlist()
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net or "<NULL>", []).append(pin)
    print("引脚数:", len(nets))
    print("网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    task = next(t for t in json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
                if t["id"].startswith("L2_10"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        ok = r.get("passed")
        detail = "" if ok else json.dumps(r.get("detail"), ensure_ascii=False)[:400]
        print(("PASS " if ok else "FAIL "), r.get("type"), detail)

    print("\nRESULT:", "PASS" if not fails else f"FAIL ({len(fails)})")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
