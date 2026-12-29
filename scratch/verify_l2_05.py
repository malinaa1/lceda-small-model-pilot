"""不重画、只复核 L2_05 当前画布的网表与断言（用于清理后验收）。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval import model_eval as me  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"


def main() -> int:
    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    tasks = json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
    task = next(t for t in tasks if t["id"].startswith("L2_05"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"),
              "" if r.get("passed") else json.dumps(r.get("detail"), ensure_ascii=False)[:200])
    print(f"\n断言 {len(res) - len(fails)}/{len(res)}", "RESULT: PASS" if not fails else "RESULT: FAIL")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
