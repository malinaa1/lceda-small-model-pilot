"""L2_06 两级稳压 5V->3.3V->2.5V：严格按题面坐标与连接顺序实现。

题面要点：
  C1(180,460) U1(400,460) C2(560,460) U2(760,460) C3(920,460)
  C4(180,620) R1(560,620) D1(920,620,rot180)
  AMS1117 引脚几何：1/2/3 在左侧 (x-60, y+10 / y / y-10)，4 在右侧 (x+50, y)
  C 引脚几何：1 在下 (x,y-20)，2 在上 (x,y+20)
  U1/U2 引脚间距只有 10，标签必须靠 lead 引出，不能直接压在引脚上

串联链路（水平）：C1 -> U1(Vin) -> V3V3 -> C2 -> U2(Vin) -> V2V5 -> C3 -> 负载
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
AMS, C100N, R10K, LED = "C5205141", "C183163", "C5879572", "C2286"

PLACE = [
    ("C1", C100N, 180, 460, 0),
    ("U1", AMS, 400, 460, 0),
    ("C2", C100N, 560, 460, 0),
    ("U2", AMS, 760, 460, 0),
    ("C3", C100N, 920, 460, 0),
    ("C4", C100N, 180, 620, 0),
    ("R1", R10K, 560, 620, 0),
    ("D1", LED, 920, 620, 180),
]

STEPS = [
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("connect_pins", {"a_designator": "C1", "a_pin": "2", "b_designator": "U1", "b_pin": "3", "net": "VIN5V"}),
    ("label_pin", {"designator": "U1", "pin": "1", "net_name": "GND", "lead": 60}),
    ("label_pin", {"designator": "U1", "pin": "2", "net_name": "V3V3", "lead": 40, "offset": 40}),
    ("connect_pins", {"a_designator": "U1", "a_pin": "4", "b_designator": "C2", "b_pin": "1", "net": "V3V3"}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("connect_pins", {"a_designator": "C2", "a_pin": "1", "b_designator": "U2", "b_pin": "3", "net": "V3V3"}),
    ("attach_port", {"designator": "U2", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("connect_pins", {"a_designator": "U2", "a_pin": "2", "b_designator": "U2", "b_pin": "4", "net": "V2V5"}),
    ("connect_pins", {"a_designator": "U2", "a_pin": "4", "b_designator": "C3", "b_pin": "1", "net": "V2V5"}),
    ("attach_port", {"designator": "C3", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("connect_pins", {"a_designator": "C4", "a_pin": "1", "b_designator": "C3", "b_pin": "1", "net": "V2V5"}),
    ("attach_port", {"designator": "C4", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "1", "b_designator": "C3", "b_pin": "1", "net": "V2V5"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "D1", "b_pin": "1", "net": "LED_25"}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
]


def main() -> int:
    print("清板:", json.dumps(clear_schematic(SID), ensure_ascii=False))
    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} ok={r.get('ok')} {json.dumps(r.get('error') or '', ensure_ascii=False)[:70]}")

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        r = executor.execute_action(name, args, SID)
        val = r.get("value") if isinstance(r.get("value"), dict) else {}
        print(f"step {i:02d} {name:13s} ok={r.get('ok')} mode={val.get('mode')} "
              f"{json.dumps(r.get('error') or '', ensure_ascii=False)[:130]}")
        if not r.get("ok"):
            bad.append((i, name, r.get("error")))

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    tasks = json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
    task = next(t for t in tasks if t["id"].startswith("L2_06"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"),
              "" if r.get("passed") else json.dumps(r.get("detail"), ensure_ascii=False)[:220])
    print("\nRESULT:", "PASS" if (not fails and not bad) else f"FAIL ({len(fails)} assertions, {len(bad)} actions)")
    return 0 if (not fails and not bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())
