"""L2_06 布局优化版（v4）：按 layout_check 新指标把远端器件收回网络附近。

v3 的电学完全正确（5 网 17 脚、DRC 零问题），但图上一眼能看出 C4 孤零零挂在左侧，
离它服务的 V2V5 网络 900 单位 —— 旧尺子给 100 分，补了 far_component / net_span
两项后降到 85 分，正好指认了这个问题。

v4 布局（世界坐标，y 越大越靠上）：
  主链 y=460：C1(200) U1(420) C2(600) U2(820) C3(1000)
  负载 y=640：R1(700) D1(880,rot180) C4(1000)
  C4 竖直对齐 C3，成为 V2V5 的第二颗去耦；R1/D1 紧贴 U2 输出侧。
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
AMS, C100N, R10K, LED = "C5205141", "C183163", "C5879572", "C2286"

PLACE = [
    ("C1", C100N, 200, 460, 0),
    ("U1", AMS, 420, 460, 0),
    ("C2", C100N, 600, 460, 0),
    ("U2", AMS, 820, 460, 0),
    ("C3", C100N, 1000, 460, 0),
    ("C4", C100N, 1000, 640, 0),
    ("R1", R10K, 700, 640, 0),
    ("D1", LED, 880, 640, 180),
]

STEPS = [
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "U1", "pin": "3", "net_name": "VIN5V", "lead": 40, "offset": -40}),
    ("connect_pins", {"a_designator": "C1", "a_pin": "2", "b_designator": "U1", "b_pin": "3", "net": "VIN5V"}),
    ("label_pin", {"designator": "U1", "pin": "1", "net_name": "GND", "lead": 100, "offset": 0}),
    ("label_pin", {"designator": "U1", "pin": "2", "net_name": "V3V3", "lead": 70, "offset": 40}),
    ("connect_pins", {"a_designator": "U1", "a_pin": "4", "b_designator": "C2", "b_pin": "1", "net": "V3V3"}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "U2", "pin": "3", "net_name": "V3V3", "lead": 50, "offset": -40}),
    ("attach_port", {"designator": "U2", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "U2", "pin": "2", "net_name": "V2V5", "lead": 70, "offset": 30}),
    ("label_pin", {"designator": "U2", "pin": "4", "net_name": "V2V5", "lead": 60, "offset": -40}),
    ("attach_port", {"designator": "C3", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "C3", "pin": "1", "net_name": "V2V5", "lead": 30, "offset": 0}),
    ("attach_port", {"designator": "C4", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "C4", "pin": "1", "net_name": "V2V5", "lead": 30, "offset": 0}),
    ("label_pin", {"designator": "R1", "pin": "1", "net_name": "V2V5", "lead": 60, "offset": 0}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "D1", "b_pin": "1", "net": "LED_25"}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
]

RETRY = 3


def main() -> int:
    print("清板:", json.dumps(clear_schematic(SID), ensure_ascii=False))
    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} ok={r.get('ok')} {json.dumps(r.get('error') or '', ensure_ascii=False)[:70]}")

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        for attempt in range(1, RETRY + 1):
            r = executor.execute_action(name, args, SID)
            val = r.get("value") if isinstance(r.get("value"), dict) else {}
            if r.get("ok"):
                tag = "" if attempt == 1 else f" (重试 {attempt - 1} 次成功)"
                print(f"step {i:02d} {name:13s} ok=True mode={val.get('mode')}{tag}")
                break
            print(f"step {i:02d} {name:13s} 第 {attempt} 次失败: {json.dumps(r.get('error') or '', ensure_ascii=False)[:110]}")
            time.sleep(0.6)
        else:
            bad.append((i, name))

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    task = next(t for t in json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
                if t["id"].startswith("L2_06"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"),
              "" if r.get("passed") else json.dumps(r.get("detail"), ensure_ascii=False)[:260])
    print("\nRESULT:", "PASS" if (not fails and not bad) else f"FAIL ({len(fails)} assertions, {len(bad)} actions)")
    return 0 if (not fails and not bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())
