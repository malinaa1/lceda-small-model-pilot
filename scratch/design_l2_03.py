"""按 L2_03 题面正确语义在 EDA 里真做一遍（大模型给动作，服务端算几何，断言裁决）。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
R10K, D1N, LED, C100N = "C5879572", "C129869", "C2286", "C183163"

PLACE = [
    ("D1", D1N, 300, 460, 0),
    ("D2", D1N, 300, 620, 0),
    ("R1", R10K, 460, 620, 0),
    ("R2", R10K, 620, 460, 0),
    ("D3", LED, 780, 460, 180),
    ("C1", C100N, 920, 620, 0),
]

STEPS = [
    ("attach_port", {"designator": "D1", "pin": "1", "net_name": "VINA", "style": "power"}),
    ("attach_port", {"designator": "D2", "pin": "1", "net_name": "VINB", "style": "power"}),
    ("connect_pins", {"a_designator": "D1", "a_pin": "2", "b_designator": "D2", "b_pin": "2", "net": "OR_OUT"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "1", "b_designator": "D1", "b_pin": "2", "net": "OR_OUT"}),
    ("attach_port", {"designator": "R1", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("connect_pins", {"a_designator": "R2", "a_pin": "1", "b_designator": "D1", "b_pin": "2", "net": "OR_OUT"}),
    ("connect_pins", {"a_designator": "R2", "a_pin": "2", "b_designator": "D3", "b_pin": "1", "net": "LED_NET"}),
    ("attach_port", {"designator": "D3", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("connect_pins", {"a_designator": "C1", "a_pin": "1", "b_designator": "R2", "b_pin": "1", "net": "OR_OUT"}),
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "GND", "style": "gnd"}),
]


def main() -> int:
    print("清板:", json.dumps(clear_schematic(SID), ensure_ascii=False))
    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} ok={r.get('ok')} {(r.get('error') or '')[:70]}")

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        r = executor.execute_action(name, args, SID)
        val = r.get("value") if isinstance(r.get("value"), dict) else {}
        print(f"step {i:02d} {name:13s} ok={r.get('ok')} mode={val.get('mode')} {(r.get('error') or '')[:90]}")
        if not r.get("ok"):
            bad.append((i, name, r.get("error")))

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    tasks = json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
    task = next(t for t in tasks if t["id"].startswith("L2_03"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"), "" if r.get("passed") else r.get("detail"))
    print("\nRESULT:", "PASS" if (not fails and not bad) else f"FAIL ({len(fails)} assertions, {len(bad)} actions)")
    return 0 if (not fails and not bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())
