"""L2_02 干净重建：清板 -> 放 6 器件（水平主干+下排支路）-> 只传语义让引擎算几何。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "0a0b8064-6aae-4bf9-a969-653627350b05"

R10K = "C5879572"
C100N = "C183163"
LED = "C2286"

PLACE = [
    ("R1", R10K, 300, 520, 0),
    ("R2", R10K, 480, 520, 0),
    ("R3", R10K, 320, 300, 0),
    ("C1", C100N, 500, 300, 0),
    ("C2", C100N, 680, 520, 0),
    ("D1", LED, 860, 520, 180),
]

STEPS = [
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "VADC"}),
    ("attach_port", {"designator": "R2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("connect_pins", {"a_designator": "R3", "a_pin": "1", "b_designator": "R2", "b_pin": "1", "net": "VADC"}),
    ("connect_pins", {"a_designator": "R3", "a_pin": "2", "b_designator": "C1", "b_pin": "1", "net": "VADC_F"}),
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C2", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "D1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
]

EXPECT = {
    "VIN5V": {"R1.1", "C2.1", "D1.1"},
    "VADC": {"R1.2", "R2.1", "R3.1"},
    "VADC_F": {"R3.2", "C1.1"},
    "GND": {"R2.2", "C1.2", "C2.2", "D1.2"},
}


def main() -> int:
    print("清板:", json.dumps(clear_schematic(SID), ensure_ascii=False))
    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} ok={r.get('ok')} {(r.get('error') or '')[:60]}")

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        r = executor.execute_action(name, args, SID)
        val = r.get("value") or {}
        mode = val.get("mode") if isinstance(val, dict) else None
        print(f"step {i:02d} {name:13s} ok={r.get('ok')} mode={mode} {(r.get('error') or '')[:80]}")
        if not r.get("ok"):
            bad.append((i, name, r.get("error")))

    nets = executor._pin_nets(SID)
    by_net = {}
    for pin, net in nets.items():
        by_net.setdefault(net, set()).add(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in by_net.items()}, ensure_ascii=False, sort_keys=True))

    ok_all = True
    for net, want in EXPECT.items():
        got = by_net.get(net, set())
        if got != want:
            ok_all = False
            print(f"FAIL {net}: 缺 {sorted(want - got)} 多 {sorted(got - want)}")
        else:
            print(f"PASS {net}: {sorted(got)}")
    extra = set(by_net) - set(EXPECT)
    if extra:
        ok_all = False
        print("多余网络:", {k: sorted(by_net[k]) for k in extra})
    print("\nRESULT:", "PASS" if (ok_all and not bad) else "FAIL")
    return 0 if ok_all and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
